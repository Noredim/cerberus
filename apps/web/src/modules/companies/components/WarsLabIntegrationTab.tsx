import React, { useEffect, useState } from 'react';
import {
  KeyRound,
  RefreshCw,
  Save,
  Copy,
  Check,
  AlertTriangle,
  Activity,
  Link2,
  ShieldCheck,
} from 'lucide-react';
import { api } from '../../../services/api';
import {
  warsLabApi,
  type WarsLabConfig,
  type WarsLabGeneratedCredentials,
  type WarsLabLogItem,
} from '../../../services/warsLabApi';

interface WarsLabIntegrationTabProps {
  companyId: string;
  isReadOnly?: boolean;
}

export const WarsLabIntegrationTab: React.FC<WarsLabIntegrationTabProps> = ({
  companyId,
  isReadOnly = false,
}) => {
  const [config, setConfig] = useState<WarsLabConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<any>(null);
  const [generating, setGenerating] = useState(false);
  const [generatedCreds, setGeneratedCreds] = useState<WarsLabGeneratedCredentials | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [logs, setLogs] = useState<WarsLabLogItem[]>([]);
  const [salesTeams, setSalesTeams] = useState<Array<{ id: string; nome: string; permite_venda_express?: boolean }>>([]);
  const [paymentMethods, setPaymentMethods] = useState<Array<{ id: string; nome: string }>>([]);

  // Form states
  const [isActive, setIsActive] = useState(false);
  const [headerName, setHeaderName] = useState('X-API-KEY');
  const [outboundUrl, setOutboundUrl] = useState('');
  const [outboundKey, setOutboundKey] = useState('');
  const [outboundToken, setOutboundToken] = useState('');
  const [segmentMap, setSegmentMap] = useState<Record<string, string | null>>({
    stelseg: null,
    stelmat: null,
    privado: null,
  });
  const [defaultTeamId, setDefaultTeamId] = useState<string>('');
  const [defaultPaymentId, setDefaultPaymentId] = useState<string>('');

  const fallbackInboundUrl = `${window.location.origin}/api/integrations/wars-lab/oportunidades`;

  const loadAll = async () => {
    setLoading(true);
    try {
      const [cfgRes, teamsRes, payRes, logsRes] = await Promise.allSettled([
        warsLabApi.getConfig(),
        api.get(`/companies/${companyId}/sales-teams`),
        api.get('/formas-pagamento'),
        warsLabApi.getLogs(30),
      ]);
      if (cfgRes.status === 'fulfilled') {
        const cfg = cfgRes.value;
        setConfig(cfg);
        setIsActive(cfg.is_active);
        setHeaderName(cfg.inbound_header_name || 'X-API-KEY');
        setOutboundUrl(cfg.outbound_return_url || '');
        setSegmentMap({
          stelseg: cfg.segment_team_map?.stelseg || null,
          stelmat: cfg.segment_team_map?.stelmat || null,
          privado: cfg.segment_team_map?.privado || null,
        });
        setDefaultTeamId(cfg.default_sales_team_id || '');
        setDefaultPaymentId(cfg.default_payment_method_id || '');
      }
      if (teamsRes.status === 'fulfilled') {
        setSalesTeams((teamsRes.value.data || []).filter((t: any) => t.ativo !== false));
      }
      if (payRes.status === 'fulfilled') {
        setPaymentMethods(Array.isArray(payRes.value.data) ? payRes.value.data : payRes.value.data?.items || []);
      }
      if (logsRes.status === 'fulfilled') {
        setLogs(logsRes.value || []);
      }
    } catch (err) {
      console.error('Erro ao carregar config Wars Lab:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (companyId) loadAll();
  }, [companyId]);

  const copyText = (id: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(id);
    setTimeout(() => setCopiedKey(null), 1800);
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const updated = await warsLabApi.updateConfig({
        inbound_header_name: headerName || 'X-API-KEY',
        outbound_return_url: outboundUrl || null,
        outbound_key: outboundKey || null,
        outbound_token: outboundToken || null,
        segment_team_map: segmentMap,
        default_sales_team_id: defaultTeamId || null,
        default_payment_method_id: defaultPaymentId || null,
        is_active: isActive,
      });
      setConfig(updated);
      setOutboundKey('');
      setOutboundToken('');
      alert('Configuração Wars Lab Projetos salva com sucesso.');
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Erro ao salvar configuração Wars Lab.');
    } finally {
      setSaving(false);
    }
  };

  const handleTestConnections = async () => {
    setTesting(true);
    try {
      const res = await warsLabApi.testConnection({
        outbound_return_url: outboundUrl.trim() || undefined,
        outbound_key: outboundKey.trim() || undefined,
        outbound_token: outboundToken.trim() || undefined,
      });
      setTestResult(res);
      const logsRes = await warsLabApi.getLogs(30).catch(() => []);
      setLogs(logsRes);
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Erro ao testar conexões Wars Lab.');
    } finally {
      setTesting(false);
    }
  };

  const handleGenerateCredentials = async () => {
    if (
      config?.has_inbound_credentials &&
      !window.confirm('Gerar novas credenciais invalidará imediatamente a chave e o token anteriores. Deseja continuar?')
    ) {
      return;
    }
    setGenerating(true);
    try {
      const creds = await warsLabApi.generateCredentials();
      setGeneratedCreds(creds);
      await loadAll();
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Erro ao gerar credenciais.');
    } finally {
      setGenerating(false);
    }
  };

  if (loading) {
    return (
      <div className="p-6 text-sm text-text-muted flex items-center gap-2">
        <RefreshCw className="w-4 h-4 animate-spin" />
        Carregando configuração Wars Lab Projetos...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Cabeçalho e Ativação */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <div className="p-2.5 rounded-lg bg-sky-500/10 text-sky-600">
            <Link2 className="w-5 h-5" />
          </div>
          <div>
            <h3 className="text-base font-bold text-text-primary">Integração Wars Lab Projetos (API v1.0)</h3>
            <p className="text-xs text-text-muted mt-0.5">
              Recebe projetos do Wars Lab direto na Venda Express, valida 100% dos COD_ERP na Empresa 01 (Stelmat) e devolve preços unitários readequados via % de desconto.
            </p>
          </div>
        </div>
        <label className="flex items-center gap-2 cursor-pointer select-none">
          <input
            type="checkbox"
            checked={isActive}
            disabled={isReadOnly}
            onChange={(e) => setIsActive(e.target.checked)}
            className="rounded border-border-subtle text-brand-primary"
          />
          <span className="text-sm font-semibold text-text-primary">Integração Ativa</span>
        </label>
      </div>

      {/* Entrada: Wars Lab -> Cerberus */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-5 space-y-4">
        <div className="flex items-center justify-between gap-3 border-b border-border-subtle pb-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            <h4 className="text-sm font-bold text-text-primary">1. Credenciais de Entrada (Wars Lab → Cerberus)</h4>
          </div>
          {!isReadOnly && (
            <button
              type="button"
              onClick={handleGenerateCredentials}
              disabled={generating}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-sky-600 text-white hover:bg-sky-700 transition-colors disabled:opacity-60"
            >
              <KeyRound className="w-3.5 h-3.5" />
              {generating ? 'Gerando...' : config?.has_inbound_credentials ? 'Rotacionar Credenciais' : 'Gerar Credenciais'}
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">URL de Recebimento (Endpoint)</label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                readOnly
                value={fallbackInboundUrl}
                className="w-full px-3 py-2 text-xs font-mono rounded-lg border border-border-subtle bg-bg-card text-text-primary"
              />
              <button
                type="button"
                onClick={() => copyText('url', fallbackInboundUrl)}
                className="p-2 rounded-lg border border-border-subtle bg-bg-card hover:bg-bg-subtle text-text-muted"
                title="Copiar URL"
              >
                {copiedKey === 'url' ? <Check className="w-4 h-4 text-emerald-600" /> : <Copy className="w-4 h-4" />}
              </button>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">Nome do Cabeçalho da Chave</label>
            <input
              type="text"
              value={headerName}
              disabled={isReadOnly}
              onChange={(e) => setHeaderName(e.target.value)}
              placeholder="X-API-KEY"
              className="w-full px-3 py-2 text-xs font-mono rounded-lg border border-border-subtle bg-bg-card text-text-primary"
            />
          </div>
        </div>

        {config?.has_inbound_credentials && !generatedCreds && (
          <div className="text-xs text-emerald-700 dark:text-emerald-300 bg-emerald-500/10 border border-emerald-500/20 rounded-lg px-3 py-2">
            Credenciais ativas configuradas (preview: <span className="font-mono font-bold">{config.inbound_key_preview}</span>). Os hashes são armazenados com sigilo no servidor.
          </div>
        )}

        {generatedCreds && (
          <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-4 space-y-2">
            <div className="flex items-center gap-2 text-xs font-bold text-amber-800 dark:text-amber-300">
              <AlertTriangle className="w-4 h-4" />
              Copie agora — estas credenciais são exibidas uma única vez!
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <div>
                <span className="block text-text-muted mb-0.5">{generatedCreds.header_name}:</span>
                <div className="flex items-center gap-1.5">
                  <code className="flex-1 px-2.5 py-1.5 rounded bg-bg-card border border-border-subtle font-mono break-all">
                    {generatedCreds.api_key}
                  </code>
                  <button
                    type="button"
                    onClick={() => copyText('key', generatedCreds.api_key)}
                    className="p-1.5 rounded border border-border-subtle bg-bg-card"
                  >
                    {copiedKey === 'key' ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>
              <div>
                <span className="block text-text-muted mb-0.5">Authorization: Bearer</span>
                <div className="flex items-center gap-1.5">
                  <code className="flex-1 px-2.5 py-1.5 rounded bg-bg-card border border-border-subtle font-mono break-all">
                    {generatedCreds.bearer_token}
                  </code>
                  <button
                    type="button"
                    onClick={() => copyText('tok', generatedCreds.bearer_token)}
                    className="p-1.5 rounded border border-border-subtle bg-bg-card"
                  >
                    {copiedKey === 'tok' ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Saída: Cerberus -> Wars Lab */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-5 space-y-4">
        <h4 className="text-sm font-bold text-text-primary border-b border-border-subtle pb-2">
          2. Credenciais de Retorno (Cerberus → Wars Lab) & Mapeamento Venda Express
        </h4>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="md:col-span-3">
            <label className="block text-xs font-semibold text-text-muted mb-1">URL de Retorno do Wars Lab</label>
            <input
              type="url"
              value={outboundUrl}
              disabled={isReadOnly}
              onChange={(e) => setOutboundUrl(e.target.value)}
              placeholder="https://projetos.warslab.com.br/api/cerberus/retorno"
              className="w-full px-3 py-2 text-xs rounded-lg border border-border-subtle bg-bg-card text-text-primary"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">
              X-API-KEY (wlk_...) {config?.has_outbound_credentials ? '— já configurada' : ''}
            </label>
            <input
              type="password"
              value={outboundKey}
              disabled={isReadOnly}
              onChange={(e) => setOutboundKey(e.target.value)}
              placeholder={config?.has_outbound_credentials ? '•••••••• (deixe vazio para manter)' : 'wlk_...'}
              className="w-full px-3 py-2 text-xs rounded-lg border border-border-subtle bg-bg-card text-text-primary"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">
              Bearer Token (wlt_...) {config?.has_outbound_credentials ? '— já configurado' : ''}
            </label>
            <input
              type="password"
              value={outboundToken}
              disabled={isReadOnly}
              onChange={(e) => setOutboundToken(e.target.value)}
              placeholder={config?.has_outbound_credentials ? '•••••••• (deixe vazio para manter)' : 'wlt_...'}
              className="w-full px-3 py-2 text-xs rounded-lg border border-border-subtle bg-bg-card text-text-primary"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">Forma de Pagamento Padrão</label>
            <select
              value={defaultPaymentId}
              disabled={isReadOnly}
              onChange={(e) => setDefaultPaymentId(e.target.value)}
              className="w-full px-3 py-2 text-xs rounded-lg border border-border-subtle bg-bg-card text-text-primary"
            >
              <option value="">Primeira disponível</option>
              {paymentMethods.map((pm) => (
                <option key={pm.id} value={pm.id}>{pm.nome}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Mapeamento de Segmento -> Equipe Venda Express */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 pt-2">
          {(['stelseg', 'stelmat', 'privado'] as const).map((seg) => (
            <div key={seg}>
              <label className="block text-xs font-semibold text-text-muted mb-1 uppercase">Segmento: {seg}</label>
              <select
                value={segmentMap[seg] || ''}
                disabled={isReadOnly}
                onChange={(e) => setSegmentMap((prev) => ({ ...prev, [seg]: e.target.value || null }))}
                className="w-full px-3 py-2 text-xs rounded-lg border border-border-subtle bg-bg-card text-text-primary"
              >
                <option value="">Usar equipe padrão</option>
                {salesTeams.map((t) => (
                  <option key={t.id} value={t.id}>{t.nome}</option>
                ))}
              </select>
            </div>
          ))}
          <div>
            <label className="block text-xs font-semibold text-text-muted mb-1">Equipe Express Padrão (Fallback)</label>
            <select
              value={defaultTeamId}
              disabled={isReadOnly}
              onChange={(e) => setDefaultTeamId(e.target.value)}
              className="w-full px-3 py-2 text-xs rounded-lg border border-border-subtle bg-bg-card text-text-primary"
            >
              <option value="">Automática (Venda Express)</option>
              {salesTeams.map((t) => (
                <option key={t.id} value={t.id}>{t.nome}</option>
              ))}
            </select>
          </div>
        </div>

        {!isReadOnly && (
          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={handleTestConnections}
              disabled={testing}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold border border-teal-500/40 bg-teal-500/10 text-teal-700 dark:text-teal-300 hover:bg-teal-500/20 disabled:opacity-60 cursor-pointer"
            >
              <Activity className={`w-3.5 h-3.5 ${testing ? 'animate-spin' : ''}`} />
              {testing ? 'Testando conexões...' : 'Testar Conexões (Entrada e Retorno)'}
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-semibold bg-brand-primary text-white hover:opacity-95 disabled:opacity-60"
            >
              <Save className="w-3.5 h-3.5" />
              {saving ? 'Salvando...' : 'Salvar Configuração Wars Lab'}
            </button>
          </div>
        )}

        {testResult && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2 text-xs">
            <div className={`p-3 rounded-lg border ${testResult.inbound?.ok ? 'border-emerald-500/30 bg-emerald-500/10' : 'border-amber-500/30 bg-amber-500/10'}`}>
              <div className="font-bold mb-1">
                1. Entrada (Wars Lab → Cerberus): {testResult.inbound?.ok ? 'OK' : 'PENDENTE'}
              </div>
              <p>{testResult.inbound?.mensagem}</p>
              {fallbackInboundUrl.includes('localhost') && (
                <p className="mt-1 text-[11px] text-amber-700 dark:text-amber-300">
                  Atenção: a URL exibida usa <strong>localhost</strong>. No servidor Wars Lab, informe o IP/domínio real do Cerberus na rede.
                </p>
              )}
            </div>
            <div className={`p-3 rounded-lg border ${testResult.outbound?.ok ? 'border-emerald-500/30 bg-emerald-500/10' : 'border-rose-500/30 bg-rose-500/10'}`}>
              <div className="font-bold mb-1">
                2. Retorno (Cerberus → Wars Lab): {testResult.outbound?.ok ? 'CONECTADO' : 'FALHA'}
              </div>
              <p>{testResult.outbound?.mensagem}</p>
              {testResult.outbound?.detalhe && (
                <p className="mt-1 font-mono text-[10px] opacity-80 break-all">{testResult.outbound.detalhe}</p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Logs */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-5 space-y-3">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-bold text-text-primary flex items-center gap-2">
            <Activity className="w-4 h-4 text-sky-600" />
            Últimos Logs (Entrada & Retorno)
          </h4>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1 text-xs font-semibold text-brand-primary hover:underline"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Atualizar
          </button>
        </div>

        {logs.length === 0 ? (
          <p className="text-xs text-text-muted py-3">Nenhuma comunicação registrada até o momento.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-left text-text-muted">
                  <th className="py-2 pr-3">Data</th>
                  <th className="py-2 pr-3">Sentido</th>
                  <th className="py-2 pr-3">ID Externo</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Latência</th>
                  <th className="py-2">Mensagem / Erro</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((lg) => (
                  <tr key={lg.id} className="border-b border-border-subtle/50">
                    <td className="py-2 pr-3 whitespace-nowrap text-text-muted">
                      {new Date(lg.created_at).toLocaleString('pt-BR')}
                    </td>
                    <td className="py-2 pr-3 font-semibold">
                      <span className={`px-2 py-0.5 rounded text-[10px] ${lg.direction === 'INBOUND' ? 'bg-sky-500/10 text-sky-600' : 'bg-emerald-500/10 text-emerald-600'}`}>
                        {lg.direction}
                      </span>
                    </td>
                    <td className="py-2 pr-3 font-mono">{lg.id_externo || '—'}</td>
                    <td className="py-2 pr-3 font-bold">
                      <span className={(lg.status_code || 0) >= 400 ? 'text-rose-600' : 'text-emerald-600'}>
                        {lg.status_code || '—'}
                      </span>
                    </td>
                    <td className="py-2 pr-3 text-text-muted">{lg.latency_ms ?? 0} ms</td>
                    <td className="py-2 text-text-muted truncate max-w-xs" title={lg.error_message || ''}>
                      {lg.error_message || 'OK'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
