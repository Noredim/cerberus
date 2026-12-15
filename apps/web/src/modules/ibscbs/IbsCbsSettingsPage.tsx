import React, { useEffect, useState } from 'react';
import { api } from '../../services/api';
import {
  Calendar,
  FileSpreadsheet,
  Layers,
  Plus,
  RefreshCw,
  Trash2,
  CheckCircle2,
  AlertTriangle,
  Calculator,
  ShieldCheck,
  TrendingUp,
  Landmark,
  FileCode2,
} from 'lucide-react';
import { Button } from '../../components/ui/Button';

type TabKey = 'calendar' | 'matrix' | 'tables' | 'simulator' | 'conference' | 'pricing' | 'public_gov' | 'xml_assisted';

export const IbsCbsSettingsPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<TabKey>('calendar');
  const [loading, setLoading] = useState(false);
  const [seeding, setSeeding] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const [calendar, setCalendar] = useState<any[]>([]);
  const [matrix, setMatrix] = useState<any[]>([]);
  const [csts, setCsts] = useState<any[]>([]);
  const [classTribs, setClassTribs] = useState<any[]>([]);
  const [schemas, setSchemas] = useState<any[]>([]);

  const [simInput, setSimInput] = useState({
    data_fato_gerador: '2027-01-15',
    ncm_codigo: '85258929',
    direcao: 'SAIDA',
    regime_emitente: 'REGULAR',
    condicao_adquirente: 'PADRAO',
    valor_mercadoria: 1000,
    frete_fornecedor: 0,
    seguro: 0,
    descontos_incondicionais: 0,
    redutor_gov_cbs_perc: 0,
    esfera_gov_destino: '',
  });
  const [simResult, setSimResult] = useState<any>(null);
  const [simLoading, setSimLoading] = useState(false);

  const [confDocId, setConfDocId] = useState('');
  const [confResult, setConfResult] = useState<any>(null);
  const [credits, setCredits] = useState<any[]>([]);
  const [confLoading, setConfLoading] = useState(false);

  const [pricingInput, setPricingInput] = useState({
    modo_preco: 'A_PARTIR_DO_CUSTO',
    metrica: 'MARGEM_LIQUIDA',
    tipo_fornecimento: 'PRODUTO',
    data_fato_gerador: '2027-01-15',
    ncm_codigo: '85258929',
    custo_liquido: 1000,
    margem_ou_markup_perc: 20,
    preco_total_fechado: 1105,
    carga_anterior_icms_iss_perc: 17,
    carga_anterior_pis_cofins_perc: 3.65,
  });
  const [pricingResult, setPricingResult] = useState<any>(null);
  const [pricingLoading, setPricingLoading] = useState(false);

  const [govInput, setGovInput] = useState({
    tp_ente_gov: 'MUNICIPIO',
    cnpj_adquirente: '03507415000144',
    data_fato_gerador: '2027-03-01',
    valor_base: 100000,
    is_presencial: false,
    is_dispensa_licitacao: false,
    is_venda_intermediario_privado: false,
    regime_emitente_efetivo: 'REGULAR',
    tp_oper_gov: 1,
    persist: false,
  });
  const [govResult, setGovResult] = useState<any>(null);
  const [govLoading, setGovLoading] = useState(false);

  const [xmlPreviewResult, setXmlPreviewResult] = useState<any>(null);
  const [assistedData, setAssistedData] = useState<any>(null);

  const [newRule, setNewRule] = useState({
    nome_regra: '',
    ncm_padrao: '',
    dispositivo_legal: '',
    anexo: '',
    direcao: 'AMBAS',
    finalidade: '',
    condicao_adquirente: 'PADRAO',
    cst_codigo: '000',
    cclasstrib_codigo: '000001',
    tratamento: 'INTEGRAL',
    perc_reducao_cbs: 0,
    perc_reducao_ibs: 0,
    prioridade: 100,
    vigencia_inicio: '2026-01-01',
  });

  const loadAll = async () => {
    setLoading(true);
    setError('');
    try {
      const [calRes, matRes, cstRes, ctRes, schRes] = await Promise.all([
        api.get('/ibscbs/calendar'),
        api.get('/ibscbs/matrix'),
        api.get('/ibscbs/cst'),
        api.get('/ibscbs/cclasstrib'),
        api.get('/ibscbs/schemas'),
      ]);
      setCalendar(calRes.data || []);
      setMatrix(matRes.data || []);
      setCsts(cstRes.data || []);
      setClassTribs(ctRes.data || []);
      setSchemas(schRes.data || []);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao carregar tabelas IBS/CBS.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSeed = async () => {
    setSeeding(true);
    setMessage('');
    setError('');
    try {
      const res = await api.post('/ibscbs/seed');
      const ins = res.data?.inserted || {};
      setMessage(
        `Tabelas oficiais sincronizadas (Calendário: ${ins.calendar || 0}, CST: ${ins.cst || 0}, cClassTrib: ${ins.cclasstrib || 0}, Schemas: ${ins.schemas || 0}).`
      );
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao sincronizar tabelas oficiais.');
    } finally {
      setSeeding(false);
    }
  };

  const handleSyncRtcDadosAbertos = async () => {
    setSeeding(true);
    setMessage('');
    setError('');
    try {
      const res = await api.post('/ibscbs/rtc/sync-dados-abertos');
      const d = res.data || {};
      setMessage(
        `Base Oficial Calculadora RTC RFB (${d.versao_base_rfb || 'OFICIAL'}) sincronizada: CST (+${d.cst_inseridos || 0} / ${d.cst_atualizados || 0} atualiz.), cClassTrib (+${d.cclasstrib_inseridos || 0} / ${d.cclasstrib_atualizados || 0} atualiz.).`
      );
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao sincronizar Dados Abertos da Calculadora RFB.');
    } finally {
      setSeeding(false);
    }
  };

  const handleAddMatrixRule = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newRule.nome_regra.trim()) return;
    setError('');
    try {
      await api.post('/ibscbs/matrix', newRule);
      setNewRule({
        ...newRule,
        nome_regra: '',
        ncm_padrao: '',
        dispositivo_legal: '',
        anexo: '',
      });
      await loadAll();
      setMessage('Regra adicionada à Matriz Fiscal IBS/CBS.');
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao adicionar regra.');
    }
  };

  const handleDeleteMatrixRule = async (id: string) => {
    try {
      await api.delete(`/ibscbs/matrix/${id}`);
      await loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao excluir regra.');
    }
  };

  const handleSimulate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSimLoading(true);
    setError('');
    try {
      const payload = {
        ...simInput,
        esfera_gov_destino: simInput.esfera_gov_destino || null,
      };
      const res = await api.post('/ibscbs/calculate-item', payload);
      setSimResult(res.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao simular cálculo IBS/CBS.');
    } finally {
      setSimLoading(false);
    }
  };

  const handleRunConference = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!confDocId.trim()) return;
    setConfLoading(true);
    setError('');
    try {
      const [res, credRes] = await Promise.all([
        api.post(`/ibscbs/conferencia/nfe/${confDocId.trim()}`),
        api.get('/ibscbs/credits', { params: { origem_id: confDocId.trim() } }),
      ]);
      setConfResult(res.data);
      setCredits(credRes.data || []);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao conferir documento fiscal.');
    } finally {
      setConfLoading(false);
    }
  };

  const handleUpdateCreditState = async (creditId: string, estado: string, valorEstimado: number) => {
    try {
      await api.patch(`/ibscbs/credits/${creditId}/status`, null, {
        params: {
          estado,
          valor_apropriado: estado === 'APROPRIADO' ? valorEstimado : 0,
        },
      });
      if (confDocId.trim()) {
        const credRes = await api.get('/ibscbs/credits', { params: { origem_id: confDocId.trim() } });
        setCredits(credRes.data || []);
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao atualizar estado do crédito.');
    }
  };

  const handleSimulatePricing = async (e: React.FormEvent) => {
    e.preventDefault();
    setPricingLoading(true);
    setError('');
    try {
      const res = await api.post('/ibscbs/simulate-pricing', pricingInput);
      setPricingResult(res.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao simular precificação comercial.');
    } finally {
      setPricingLoading(false);
    }
  };

  const handleEvaluateGov = async (e: React.FormEvent) => {
    e.preventDefault();
    setGovLoading(true);
    setError('');
    try {
      const res = await api.post('/ibscbs/public-gov/evaluate', govInput);
      setGovResult(res.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao avaliar compra governamental.');
    } finally {
      setGovLoading(false);
    }
  };

  const handleGenerateXmlPreview = async () => {
    setError('');
    try {
      const [xmlRes, assRes] = await Promise.all([
        api.post('/ibscbs/xml/build-preview', {
          data_fato_gerador: simInput.data_fato_gerador,
          qtd_parcelas: 1,
          items: [
            {
              item_id: '1',
              ncm_codigo: simInput.ncm_codigo,
              valor_mercadoria: simInput.valor_mercadoria,
              frete_fornecedor: simInput.frete_fornecedor,
              descontos_incondicionais: simInput.descontos_incondicionais,
            },
          ],
        }),
        api.get('/ibscbs/assisted'),
      ]);
      setXmlPreviewResult(xmlRes.data);
      setAssistedData(assRes.data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Erro ao gerar preview XML / Apuração Assistida.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Reforma Tributária — IBS / CBS</h1>
          <p className="text-sm text-text-muted">
            Tabelas oficiais versionadas, calendário de transição (2026–2033+) e Matriz Fiscal por NCM/operação (LC 214/2025).
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={handleSeed} disabled={seeding} variant="outline" className="gap-2">
            <RefreshCw className={`w-4 h-4 ${seeding ? 'animate-spin' : ''}`} />
            Sincronizar Padrão Oficial
          </Button>
          <Button onClick={handleSyncRtcDadosAbertos} disabled={seeding} className="gap-2 bg-teal-600 hover:bg-teal-700 text-white">
            <RefreshCw className={`w-4 h-4 ${seeding ? 'animate-spin' : ''}`} />
            Sincronizar Dados Abertos (Calculadora RFB)
          </Button>
        </div>
      </div>

      {message && (
        <div className="p-3 rounded-lg border border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{message}</span>
        </div>
      )}
      {error && (
        <div className="p-3 rounded-lg border border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300 text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="flex gap-2 border-b border-border-subtle">
        <button
          type="button"
          onClick={() => setActiveTab('calendar')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'calendar'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <Calendar className="w-4 h-4" />
          Calendário & Alíquotas ({calendar.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('matrix')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'matrix'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <Layers className="w-4 h-4" />
          Matriz Fiscal IBS/CBS ({matrix.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('tables')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'tables'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <FileSpreadsheet className="w-4 h-4" />
          CST / cClassTrib / Schemas ({csts.length + classTribs.length})
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('simulator')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'simulator'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <Calculator className="w-4 h-4" />
          Simulador por Item
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('conference')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'conference'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <ShieldCheck className="w-4 h-4" />
          Conferência XML & Créditos
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('pricing')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'pricing'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <TrendingUp className="w-4 h-4" />
          Precificação & Reequilíbrio
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('public_gov')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'public_gov'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <Landmark className="w-4 h-4" />
          Compras Públicas (Art. 472/473)
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('xml_assisted')}
          className={`px-4 py-2.5 text-xs font-bold border-b-2 transition-colors flex items-center gap-2 ${
            activeTab === 'xml_assisted'
              ? 'border-brand-primary text-brand-primary'
              : 'border-transparent text-text-muted hover:text-text-primary'
          }`}
        >
          <FileCode2 className="w-4 h-4" />
          XML & Apuração Assistida
        </button>
      </div>

      {loading ? (
        <div className="p-8 text-center text-sm text-text-muted">Carregando tabelas...</div>
      ) : activeTab === 'calendar' ? (
        <div className="bg-bg-surface border border-border-subtle rounded-xl overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-bg-deep text-text-muted uppercase">
              <tr>
                <th className="px-4 py-3">Ano</th>
                <th className="px-4 py-3">Tributo / Regra</th>
                <th className="px-4 py-3 text-right">Alíq. Referência</th>
                <th className="px-4 py-3 text-right">Alíq. Aplicação</th>
                <th className="px-4 py-3 text-right">Fator ICMS/ISS</th>
                <th className="px-4 py-3">Ato Legal</th>
                <th className="px-4 py-3">Observações</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {calendar.map((row) => (
                <tr key={row.id} className="hover:bg-bg-deep/40">
                  <td className="px-4 py-2.5 font-bold text-text-primary">{row.ano}</td>
                  <td className="px-4 py-2.5 font-mono text-brand-primary">{row.esfera_ou_tributo}</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{Number(row.aliquota_referencia).toFixed(2)}%</td>
                  <td className="px-4 py-2.5 text-right font-bold tabular-nums">{Number(row.aliquota_aplicacao).toFixed(2)}%</td>
                  <td className="px-4 py-2.5 text-right tabular-nums">{(Number(row.fator_transicao_vigente) * 100).toFixed(0)}%</td>
                  <td className="px-4 py-2.5 text-text-secondary">{row.ato_legal || '—'}</td>
                  <td className="px-4 py-2.5 text-text-muted max-w-md">{row.observacoes || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : activeTab === 'matrix' ? (
        <div className="space-y-4">
          <form onSubmit={handleAddMatrixRule} className="bg-bg-surface border border-border-subtle rounded-xl p-4 grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
            <div className="md:col-span-2">
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Nome da Regra *</label>
              <input
                type="text"
                required
                value={newRule.nome_regra}
                onChange={(e) => setNewRule({ ...newRule, nome_regra: e.target.value })}
                placeholder="Ex.: Câmeras CFTV — Tributação Padrão"
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
              />
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">NCM / Prefixo</label>
              <input
                type="text"
                value={newRule.ncm_padrao}
                onChange={(e) => setNewRule({ ...newRule, ncm_padrao: e.target.value })}
                placeholder="Ex.: 852589"
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
              />
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">CST</label>
              <select
                value={newRule.cst_codigo}
                onChange={(e) => setNewRule({ ...newRule, cst_codigo: e.target.value })}
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
              >
                {csts.map((c) => (
                  <option key={c.id} value={c.codigo}>
                    {c.codigo} — {c.descricao}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">cClassTrib</label>
              <input
                type="text"
                value={newRule.cclasstrib_codigo}
                onChange={(e) => setNewRule({ ...newRule, cclasstrib_codigo: e.target.value })}
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary font-mono"
              />
            </div>
            <div>
              <Button type="submit" className="w-full gap-1.5 text-xs">
                <Plus className="w-3.5 h-3.5" />
                Adicionar Regra
              </Button>
            </div>
          </form>

          <div className="bg-bg-surface border border-border-subtle rounded-xl overflow-hidden">
            <table className="w-full text-xs text-left">
              <thead className="bg-bg-deep text-text-muted uppercase">
                <tr>
                  <th className="px-4 py-3">Regra</th>
                  <th className="px-4 py-3">NCM</th>
                  <th className="px-4 py-3">CST / cClassTrib</th>
                  <th className="px-4 py-3">Tratamento</th>
                  <th className="px-4 py-3 text-right">Red. CBS / IBS</th>
                  <th className="px-4 py-3">Vigência</th>
                  <th className="px-4 py-3 w-12"></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {matrix.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-6 text-center text-text-muted italic">
                      Nenhuma regra específica cadastrada na Matriz Fiscal IBS/CBS.
                    </td>
                  </tr>
                ) : (
                  matrix.map((r) => (
                    <tr key={r.id} className="hover:bg-bg-deep/40">
                      <td className="px-4 py-2.5 font-semibold text-text-primary">{r.nome_regra}</td>
                      <td className="px-4 py-2.5 font-mono">{r.ncm_padrao || 'Geral'}</td>
                      <td className="px-4 py-2.5 font-mono">
                        {r.cst_codigo} / {r.cclasstrib_codigo}
                      </td>
                      <td className="px-4 py-2.5">{r.tratamento}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        {Number(r.perc_reducao_cbs).toFixed(1)}% / {Number(r.perc_reducao_ibs).toFixed(1)}%
                      </td>
                      <td className="px-4 py-2.5">{r.vigencia_inicio}</td>
                      <td className="px-4 py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => handleDeleteMatrixRule(r.id)}
                          className="text-rose-600 hover:text-rose-700 p-1"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      ) : activeTab === 'tables' ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-bg-surface border border-border-subtle rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b border-border-subtle font-bold text-xs uppercase text-text-muted">
              Tabela CST (IBS/CBS)
            </div>
            <table className="w-full text-xs text-left">
              <tbody className="divide-y divide-border-subtle">
                {csts.map((c) => (
                  <tr key={c.id}>
                    <td className="px-4 py-2 font-mono font-bold text-brand-primary">{c.codigo}</td>
                    <td className="px-4 py-2 text-text-primary">{c.descricao}</td>
                    <td className="px-4 py-2 text-text-muted">{c.versao}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="bg-bg-surface border border-border-subtle rounded-xl overflow-hidden">
            <div className="px-4 py-3 border-b border-border-subtle font-bold text-xs uppercase text-text-muted">
              Schemas & Notas Técnicas ({schemas.length})
            </div>
            <table className="w-full text-xs text-left">
              <tbody className="divide-y divide-border-subtle">
                {schemas.map((s) => (
                  <tr key={s.id}>
                    <td className="px-4 py-2 font-bold text-text-primary">
                      {s.nota_tecnica} {s.versao_schema}
                    </td>
                    <td className="px-4 py-2 font-mono text-text-secondary">{s.regra_validacao || '—'}</td>
                    <td className="px-4 py-2 text-text-muted">Prod: {s.vigencia_producao || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ) : activeTab === 'simulator' ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <form onSubmit={handleSimulate} className="lg:col-span-6 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-bold text-text-primary">Parâmetros da Operação</h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Data Fato Gerador</label>
                <input
                  type="date"
                  value={simInput.data_fato_gerador}
                  onChange={(e) => setSimInput({ ...simInput, data_fato_gerador: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">NCM</label>
                <input
                  type="text"
                  value={simInput.ncm_codigo}
                  onChange={(e) => setSimInput({ ...simInput, ncm_codigo: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary font-mono"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Regime Emitente</label>
                <select
                  value={simInput.regime_emitente}
                  onChange={(e) => setSimInput({ ...simInput, regime_emitente: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                >
                  <option value="REGULAR">Regime Regular</option>
                  <option value="SIMPLES_DAS">Simples Nacional (DAS)</option>
                  <option value="SIMPLES_OPCAO_REGULAR">Simples Opção Regular</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Valor Mercadoria (R$)</label>
                <input
                  type="number"
                  step="0.01"
                  value={simInput.valor_mercadoria}
                  onChange={(e) => setSimInput({ ...simInput, valor_mercadoria: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Frete Fornecedor (R$)</label>
                <input
                  type="number"
                  step="0.01"
                  value={simInput.frete_fornecedor}
                  onChange={(e) => setSimInput({ ...simInput, frete_fornecedor: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Desc. Incondicional (R$)</label>
                <input
                  type="number"
                  step="0.01"
                  value={simInput.descontos_incondicionais}
                  onChange={(e) => setSimInput({ ...simInput, descontos_incondicionais: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Redutor Gov CBS (%)</label>
                <input
                  type="number"
                  step="0.1"
                  value={simInput.redutor_gov_cbs_perc}
                  onChange={(e) => setSimInput({ ...simInput, redutor_gov_cbs_perc: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Destinação Gov IBS</label>
                <select
                  value={simInput.esfera_gov_destino}
                  onChange={(e) => setSimInput({ ...simInput, esfera_gov_destino: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                >
                  <option value="">Padrão (Não Governamental)</option>
                  <option value="MUNICIPAL">Município</option>
                  <option value="ESTADUAL">Estado</option>
                  <option value="UNIAO">União</option>
                </select>
              </div>
            </div>
            <Button type="submit" disabled={simLoading} className="w-full text-xs">
              {simLoading ? 'Calculando...' : 'Calcular Item (Motor IBS/CBS)'}
            </Button>
          </form>

          <div className="lg:col-span-6 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-text-primary">Memória de Cálculo</h3>
            {!simResult ? (
              <p className="text-text-muted italic">Preencha os parâmetros e clique em Calcular Item.</p>
            ) : (
              <div className="space-y-2">
                <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle space-y-1">
                  <div><strong>Enquadramento:</strong> {simResult.enquadramento?.nome_regra} ({simResult.enquadramento?.status_enquadramento})</div>
                  <div className="font-mono">CST: {simResult.enquadramento?.cst_codigo} | cClassTrib: {simResult.enquadramento?.cclasstrib_codigo}</div>
                </div>
                <div className="grid grid-cols-2 gap-2 font-mono">
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">Base de Cálculo</span>
                    <strong className="text-sm">R$ {Number(simResult.base_calculo).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">Total IBS + CBS</span>
                    <strong className="text-sm text-brand-primary">R$ {Number(simResult.valores?.total_ibscbs).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">CBS ({Number(simResult.aliquotas?.cbs_efetiva).toFixed(4)}%)</span>
                    <strong>R$ {Number(simResult.valores?.cbs).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">IBS UF ({Number(simResult.aliquotas?.ibs_uf_efetiva).toFixed(4)}%) / Mun ({Number(simResult.aliquotas?.ibs_mun_efetiva).toFixed(4)}%)</span>
                    <strong>R$ {Number(simResult.valores?.ibs_uf).toFixed(2)} / R$ {Number(simResult.valores?.ibs_mun).toFixed(2)}</strong>
                  </div>
                </div>
                <div className="text-[11px] text-text-muted">
                  Demonstrativo 2026: <strong>{simResult.is_demonstrativo_2026 ? 'Sim (sem crédito/financeiro)' : 'Não'}</strong> • Gera crédito ordinário: <strong>{simResult.gera_credito_ordinario ? 'Sim' : 'Não'}</strong>
                </div>
                {simResult.rtc_auditoria && (
                  <div className="p-3 rounded-lg border border-teal-500/30 bg-teal-500/5 text-xs space-y-1">
                    <div className="flex items-center justify-between font-bold text-teal-700 dark:text-teal-300">
                      <span>Auditoria Cruzada — Calculadora Oficial RFB (RTC)</span>
                      <span>{simResult.rtc_auditoria.conforme_rfb ? 'CONFORME RFB' : 'DIVERGENTE RFB'}</span>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <div>CBS RFB: <strong>R$ {Number(simResult.rtc_auditoria.rtc_cbs || 0).toFixed(2)}</strong></div>
                      <div>IBS RFB: <strong>R$ {Number(simResult.rtc_auditoria.rtc_ibs || 0).toFixed(2)}</strong></div>
                      <div>Imposto Seletivo: <strong>R$ {Number(simResult.rtc_auditoria.rtc_imposto_seletivo || 0).toFixed(2)}</strong></div>
                    </div>
                    {simResult.rtc_auditoria.ncm_descricao_rfb && (
                      <div className="text-[11px] text-text-muted">
                        NCM Oficial RFB ({simResult.rtc_auditoria.ncm_valido_rfb ? 'Válido' : 'Não encontrado'}): {simResult.rtc_auditoria.ncm_descricao_rfb}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      ) : activeTab === 'conference' ? (
        <div className="space-y-4">
          <form onSubmit={handleRunConference} className="bg-bg-surface border border-border-subtle rounded-xl p-4 flex flex-col sm:flex-row gap-3 items-end">
            <div className="flex-1">
              <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">ID do Documento Fiscal (NF-e)</label>
              <input
                type="text"
                value={confDocId}
                onChange={(e) => setConfDocId(e.target.value)}
                placeholder="UUID do FiscalDocument para conferir XML vs Motor IBS/CBS"
                className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary font-mono"
              />
            </div>
            <Button type="submit" disabled={confLoading} className="text-xs">
              {confLoading ? 'Conferindo...' : 'Conferir XML vs Motor'}
            </Button>
          </form>

          {confResult && (
            <div className="space-y-4">
              <div className="bg-bg-surface border border-border-subtle rounded-xl p-4 text-xs flex flex-wrap gap-4">
                <span><strong>Chave:</strong> <span className="font-mono">{confResult.chave_acesso}</span></span>
                <span><strong>Emitente:</strong> {confResult.emitente_cnpj}</span>
                <span><strong>Regime:</strong> {confResult.regime_emitente}</span>
                <span><strong>Comprovado:</strong> {confResult.perfil_comprovado ? 'Sim' : 'Pendente'}</span>
              </div>
              <div className="bg-bg-surface border border-border-subtle rounded-xl overflow-hidden">
                <table className="w-full text-xs text-left">
                  <thead className="bg-bg-deep text-text-muted uppercase">
                    <tr>
                      <th className="px-3 py-2">#</th>
                      <th className="px-3 py-2">Produto</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">XML CBS/IBS</th>
                      <th className="px-3 py-2 text-right">Calc CBS/IBS</th>
                      <th className="px-3 py-2 text-right">Dif.</th>
                      <th className="px-3 py-2">Crédito</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-subtle">
                    {(confResult.items || []).map((it: any) => (
                      <tr key={it.n_item}>
                        <td className="px-3 py-2 font-mono">{it.n_item}</td>
                        <td className="px-3 py-2">{it.xProd}</td>
                        <td className="px-3 py-2 font-semibold">{it.status_conferencia}</td>
                        <td className="px-3 py-2 text-right font-mono">{it.xml.cbs.toFixed(2)} / {it.xml.ibs.toFixed(2)}</td>
                        <td className="px-3 py-2 text-right font-mono">{it.calculado.cbs.toFixed(2)} / {it.calculado.ibs.toFixed(2)}</td>
                        <td className="px-3 py-2 text-right font-mono text-rose-600">{it.diferenca.cbs.toFixed(2)} / {it.diferenca.ibs.toFixed(2)}</td>
                        <td className="px-3 py-2">{it.estado_credito}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {credits.length > 0 && (
                <div className="bg-bg-surface border border-border-subtle rounded-xl overflow-hidden">
                  <div className="px-4 py-2.5 border-b border-border-subtle font-bold text-xs uppercase text-text-muted">
                    Controle de Créditos por Item e Tributo
                  </div>
                  <table className="w-full text-xs text-left">
                    <tbody className="divide-y divide-border-subtle">
                      {credits.map((c) => (
                        <tr key={c.id}>
                          <td className="px-3 py-2 font-mono">Item {c.item_ref}</td>
                          <td className="px-3 py-2 font-bold">{c.tributo}</td>
                          <td className="px-3 py-2 font-mono">Est: R$ {Number(c.valor_estimado).toFixed(2)}</td>
                          <td className="px-3 py-2 font-mono">Aprop: R$ {Number(c.valor_apropriado).toFixed(2)}</td>
                          <td className="px-3 py-2 font-semibold">{c.estado}</td>
                          <td className="px-3 py-2 text-right space-x-1">
                            <button type="button" onClick={() => handleUpdateCreditState(c.id, 'APROPRIADO', Number(c.valor_estimado))} className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-700 text-[10px] font-bold">Apropriar</button>
                            <button type="button" onClick={() => handleUpdateCreditState(c.id, 'AJUSTADO_ESTORNADO', 0)} className="px-2 py-0.5 rounded bg-rose-500/15 text-rose-700 text-[10px] font-bold">Estornar</button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      ) : activeTab === 'pricing' ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <form onSubmit={handleSimulatePricing} className="lg:col-span-6 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-bold text-text-primary">Simulação Comercial & Reequilíbrio (Art. 374)</h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Modo de Preço</label>
                <select
                  value={pricingInput.modo_preco}
                  onChange={(e) => setPricingInput({ ...pricingInput, modo_preco: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                >
                  <option value="A_PARTIR_DO_CUSTO">A partir do Custo Líquido</option>
                  <option value="TOTAL_FECHADO">Decompor Total Fechado</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Métrica</label>
                <select
                  value={pricingInput.metrica}
                  onChange={(e) => setPricingInput({ ...pricingInput, metrica: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                >
                  <option value="MARGEM_LIQUIDA">Margem s/ Preço Líquido</option>
                  <option value="MARKUP_SOBRE_CUSTO">Markup s/ Custo</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Data Fato Gerador</label>
                <input
                  type="date"
                  value={pricingInput.data_fato_gerador}
                  onChange={(e) => setPricingInput({ ...pricingInput, data_fato_gerador: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Fornecimento (Art. 7º)</label>
                <select
                  value={pricingInput.tipo_fornecimento}
                  onChange={(e) => setPricingInput({ ...pricingInput, tipo_fornecimento: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                >
                  <option value="PRODUTO">Equipamento / Produto</option>
                  <option value="INSTALACAO">Instalação</option>
                  <option value="LICENCA">Licença</option>
                  <option value="MONITORAMENTO">Monitoramento</option>
                </select>
              </div>
              {pricingInput.modo_preco === 'A_PARTIR_DO_CUSTO' ? (
                <>
                  <div>
                    <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Custo Líquido (R$)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={pricingInput.custo_liquido}
                      onChange={(e) => setPricingInput({ ...pricingInput, custo_liquido: Number(e.target.value) })}
                      className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                    />
                  </div>
                  <div>
                    <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Margem / Markup (%)</label>
                    <input
                      type="number"
                      step="0.01"
                      value={pricingInput.margem_ou_markup_perc}
                      onChange={(e) => setPricingInput({ ...pricingInput, margem_ou_markup_perc: Number(e.target.value) })}
                      className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                    />
                  </div>
                </>
              ) : (
                <div className="col-span-2">
                  <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Preço Total Fechado (R$)</label>
                  <input
                    type="number"
                    step="0.01"
                    value={pricingInput.preco_total_fechado}
                    onChange={(e) => setPricingInput({ ...pricingInput, preco_total_fechado: Number(e.target.value) })}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                  />
                </div>
              )}
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Carga Ant. ICMS/ISS (%)</label>
                <input
                  type="number"
                  step="0.01"
                  value={pricingInput.carga_anterior_icms_iss_perc}
                  onChange={(e) => setPricingInput({ ...pricingInput, carga_anterior_icms_iss_perc: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Carga Ant. PIS/COFINS (%)</label>
                <input
                  type="number"
                  step="0.01"
                  value={pricingInput.carga_anterior_pis_cofins_perc}
                  onChange={(e) => setPricingInput({ ...pricingInput, carga_anterior_pis_cofins_perc: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
            </div>
            <Button type="submit" disabled={pricingLoading} className="w-full text-xs">
              {pricingLoading ? 'Simulando...' : 'Simular Preço & Reequilíbrio'}
            </Button>
          </form>

          <div className="lg:col-span-6 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-text-primary">Resultado Comercial & Impacto Tributário</h3>
            {!pricingResult ? (
              <p className="text-text-muted italic">Configure os parâmetros e clique em Simular.</p>
            ) : (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-2 font-mono">
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">Preço-Base Líquido</span>
                    <strong className="text-sm">R$ {Number(pricingResult.preco_base_liquido).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">Total do Cliente</span>
                    <strong className="text-sm text-brand-primary">R$ {Number(pricingResult.total_cliente).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">CBS / IBS UF / IBS Mun</span>
                    <strong>R$ {Number(pricingResult.cbs_valor).toFixed(2)} / {Number(pricingResult.ibs_uf_valor).toFixed(2)} / {Number(pricingResult.ibs_mun_valor).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">Margem s/ Base</span>
                    <strong className="text-emerald-600">{Number(pricingResult.margem_sobre_base_perc).toFixed(2)}%</strong>
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-bg-deep border border-border-subtle space-y-1 font-mono">
                  <div className="font-sans font-bold text-text-primary">Simulação de Reequilíbrio (Art. 374 — Ano {pricingResult.ano})</div>
                  <div>Carga Anterior: R$ {Number(pricingResult.reequilibrio_art_374?.carga_anterior_valor).toFixed(2)}</div>
                  <div>Carga Transição ({(Number(pricingResult.reequilibrio_art_374?.fator_icms_iss_vigente) * 100).toFixed(0)}% ICMS/ISS + IBS/CBS): R$ {Number(pricingResult.reequilibrio_art_374?.carga_nova_total_valor).toFixed(2)}</div>
                  <div className="font-bold">Delta Tributário: {Number(pricingResult.reequilibrio_art_374?.delta_tributario) >= 0 ? '+' : ''}R$ {Number(pricingResult.reequilibrio_art_374?.delta_tributario).toFixed(2)}</div>
                </div>
              </div>
            )}
          </div>
        </div>
      ) : activeTab === 'public_gov' ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <form onSubmit={handleEvaluateGov} className="lg:col-span-6 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-bold text-text-primary">Avaliação de Compra Governamental (Arts. 370, 372, 472, 473)</h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Ente Contratante (tpEnteGov)</label>
                <select
                  value={govInput.tp_ente_gov}
                  onChange={(e) => setGovInput({ ...govInput, tp_ente_gov: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                >
                  <option value="MUNICIPIO">Município</option>
                  <option value="ESTADO">Estado</option>
                  <option value="DF">Distrito Federal</option>
                  <option value="UNIAO">União</option>
                  <option value="CONSORCIO">Consórcio Público</option>
                  <option value="EMPRESA_PUBLICA_SEM">Empresa Pública / SEM</option>
                </select>
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Data Fato Gerador</label>
                <input
                  type="date"
                  value={govInput.data_fato_gerador}
                  onChange={(e) => setGovInput({ ...govInput, data_fato_gerador: e.target.value })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">Valor Base (R$)</label>
                <input
                  type="number"
                  step="0.01"
                  value={govInput.valor_base}
                  onChange={(e) => setGovInput({ ...govInput, valor_base: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold uppercase text-text-muted mb-1">tpOperGov</label>
                <select
                  value={govInput.tp_oper_gov}
                  onChange={(e) => setGovInput({ ...govInput, tp_oper_gov: Number(e.target.value) })}
                  className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-deep text-text-primary"
                >
                  <option value={1}>1 — Fornecimento c/ pag. posterior</option>
                  <option value={2}>2 — Recebimento após fornecimento</option>
                  <option value={3}>3 — Fornecimento c/ pag. realizado</option>
                  <option value={4}>4 — Recebimento antecipado</option>
                </select>
              </div>
            </div>
            <div className="space-y-1.5 text-xs">
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={govInput.is_presencial} onChange={(e) => setGovInput({ ...govInput, is_presencial: e.target.checked })} />
                Aquisição Presencial
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={govInput.is_dispensa_licitacao} onChange={(e) => setGovInput({ ...govInput, is_dispensa_licitacao: e.target.checked })} />
                Dispensada de Licitação
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" checked={govInput.is_venda_intermediario_privado} onChange={(e) => setGovInput({ ...govInput, is_venda_intermediario_privado: e.target.checked })} />
                Venda para Integradora Privada (revenda ao ente público)
              </label>
            </div>
            <Button type="submit" disabled={govLoading} className="w-full text-xs">
              {govLoading ? 'Avaliando...' : 'Avaliar Redutor & Destinação (gCompraGov)'}
            </Button>
          </form>

          <div className="lg:col-span-6 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-3 text-xs">
            <h3 className="text-sm font-bold text-text-primary">Resultado Legal & Composição gCompraGov</h3>
            {!govResult ? (
              <p className="text-text-muted italic">Configure o contrato público e clique em Avaliar.</p>
            ) : (
              <div className="space-y-2">
                <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle space-y-1">
                  <div><strong>Redutor CBS (Art. 472):</strong> {govResult.elegivel_redutor_art_472 ? `Elegível (${govResult.p_redutor_cbs}%)` : 'Não elegível'} — {govResult.justificativa_redutor}</div>
                  <div><strong>Destinação (Art. 473):</strong> {govResult.elegivel_destinacao_art_473 ? 'Elegível' : 'Não elegível'} — {govResult.justificativa_destinacao}</div>
                </div>
                <div className="grid grid-cols-3 gap-2 font-mono">
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">CBS</span>
                    <strong>R$ {Number(govResult.calculo?.valores?.cbs).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">IBS UF</span>
                    <strong>R$ {Number(govResult.calculo?.valores?.ibs_uf).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">IBS Municipal</span>
                    <strong>R$ {Number(govResult.calculo?.valores?.ibs_mun).toFixed(2)}</strong>
                  </div>
                </div>
                <div className="p-2 rounded bg-bg-deep border border-border-subtle font-mono text-[11px]">
                  gCompraGov: tpEnteGov={govResult.gCompraGov?.tpEnteGov} | pRedutor={govResult.gCompraGov?.pRedutor}% | tpOperGov={govResult.gCompraGov?.tpOperGov}
                </div>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          <div className="bg-bg-surface border border-border-subtle rounded-xl p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs">
              <strong className="text-text-primary block">Prévia XML NF-e (NT 2025.002 v1.61) & Conciliação RFB/CGIBS</strong>
              <span className="text-text-muted">Gera tags &lt;IBSCBS&gt;, vItem, vNF, vNFTot, duplicatas e consulta saldos separados de CBS e IBS.</span>
            </div>
            <Button type="button" onClick={handleGenerateXmlPreview} className="text-xs">
              Gerar Preview XML & Carregar Apuração
            </Button>
          </div>

          {xmlPreviewResult && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <div className="lg:col-span-7 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-2 text-xs">
                <div className="flex flex-wrap gap-4 font-mono">
                  <span><strong>Schema:</strong> {xmlPreviewResult.schema_nt}</span>
                  <span><strong>vNF:</strong> R$ {Number(xmlPreviewResult.vNF).toFixed(2)}</span>
                  <span><strong>vNFTot:</strong> R$ {Number(xmlPreviewResult.vNFTot).toFixed(2)}</span>
                  <span><strong>Financeiro:</strong> R$ {Number(xmlPreviewResult.valor_faturado_financeiro).toFixed(2)}</span>
                </div>
                <pre className="p-3 rounded-lg bg-bg-deep border border-border-subtle text-[11px] font-mono overflow-x-auto max-h-72">
                  {xmlPreviewResult.xml_preview}
                </pre>
              </div>
              <div className="lg:col-span-5 bg-bg-surface border border-border-subtle rounded-xl p-4 space-y-2 text-xs">
                <h4 className="font-bold text-text-primary">Apuração Assistida (Separação CBS × IBS)</h4>
                <div className="grid grid-cols-2 gap-2 font-mono">
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">CBS (RFB)</span>
                    <strong>R$ {Number(assistedData?.resumo_separado?.cbs_saldo_liquido || 0).toFixed(2)}</strong>
                  </div>
                  <div className="p-2.5 rounded-lg bg-bg-deep border border-border-subtle">
                    <span className="text-text-muted block">IBS (CGIBS)</span>
                    <strong>R$ {Number(assistedData?.resumo_separado?.ibs_saldo_liquido || 0).toFixed(2)}</strong>
                  </div>
                </div>
                <p className="text-[11px] text-text-muted">Compensação cruzada CBS × IBS bloqueada por regra legal.</p>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default IbsCbsSettingsPage;
