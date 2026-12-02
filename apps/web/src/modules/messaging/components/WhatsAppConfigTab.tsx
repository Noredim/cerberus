import React, { useState, useEffect } from 'react';
import { QrCode, RefreshCw, PowerOff, Send, CheckCircle2, AlertTriangle, Save, Smartphone, Clock } from 'lucide-react';
import { api } from '../../../services/api';
import { Button } from '../../../components/ui/Button';
import { Input } from '../../../components/ui/Input';

interface WhatsAppStatusData {
  id: string;
  session_name: string;
  status: string;
  phone_number?: string | null;
  profile_name?: string | null;
  qr_code_base64?: string | null;
  qr_text?: string | null;
  bridge_online?: boolean;
  message_template: string;
  proposal_message_template?: string;
  is_active: boolean;
  last_connected_at?: string | null;
  notice?: string;
}

interface WhatsAppLogItem {
  id: string;
  action_key: string;
  recipient_phone: string;
  message_body: string;
  status: string;
  delivery_status?: string;
  error_message?: string | null;
  sent_at?: string | null;
  delivered_at?: string | null;
  read_at?: string | null;
  created_at: string;
  requested_by_user_name: string;
}

export const WhatsAppConfigTab: React.FC = () => {
  const [statusData, setStatusData] = useState<WhatsAppStatusData | null>(null);
  const [logs, setLogs] = useState<WhatsAppLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [savingTemplate, setSavingTemplate] = useState(false);
  const [testingSend, setTestingSend] = useState(false);

  const [templateTab, setTemplateTab] = useState<'PROPOSAL' | 'ONBOARDING'>('PROPOSAL');
  const [template, setTemplate] = useState('');
  const [proposalTemplate, setProposalTemplate] = useState('');
  const [isActive, setIsActive] = useState(true);
  const [testPhone, setTestPhone] = useState('');
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [stRes, logsRes] = await Promise.all([
        api.get('/messaging/whatsapp/status'),
        api.get('/messaging/whatsapp/logs', { params: { limit: 30 } }),
      ]);
      setStatusData(stRes.data);
      setTemplate(stRes.data.message_template || '');
      setProposalTemplate(stRes.data.proposal_message_template || '');
      setIsActive(Boolean(stRes.data.is_active));
      setLogs(logsRes.data?.items || []);
    } catch (err: any) {
      console.error('Erro ao carregar configuração de WhatsApp:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  // Auto-polling a cada 3s enquanto estiver aguardando leitura do QR Code ou conectando
  useEffect(() => {
    const st = statusData?.status;
    if (st !== 'QR_READY' && st !== 'CONNECTING') return;

    const timer = setInterval(async () => {
      try {
        const res = await api.get('/messaging/whatsapp/status');
        setStatusData(res.data);
        if (res.data?.status === 'CONNECTED') {
          setFeedback({
            type: 'ok',
            text: `WhatsApp conectado com sucesso${res.data.phone_number ? ` (${res.data.phone_number})` : ''}!`,
          });
        }
      } catch {
        // ignore transient polling error
      }
    }, 3000);

    return () => clearInterval(timer);
  }, [statusData?.status]);

  const handleGenerateQr = async () => {
    setConnecting(true);
    setFeedback(null);
    try {
      const res = await api.post('/messaging/whatsapp/connect');
      setStatusData(res.data);
      setFeedback({
        type: 'ok',
        text: 'Sessão QR Code gerada! Escaneie o QR Code com o WhatsApp da empresa (Aparelhos Conectados > Conectar um aparelho).',
      });
    } catch (err: any) {
      setFeedback({
        type: 'err',
        text: err.response?.data?.detail || 'Erro ao iniciar sessão de QR Code do WhatsApp.',
      });
    } finally {
      setConnecting(false);
    }
  };

  const handleDisconnect = async () => {
    setConnecting(true);
    setFeedback(null);
    try {
      const res = await api.post('/messaging/whatsapp/disconnect');
      setStatusData(res.data);
      setFeedback({ type: 'ok', text: 'Sessão do WhatsApp desconectada.' });
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.response?.data?.detail || 'Erro ao desconectar sessão.' });
    } finally {
      setConnecting(false);
    }
  };

  const handleSaveTemplate = async () => {
    setSavingTemplate(true);
    setFeedback(null);
    try {
      const res = await api.put('/messaging/whatsapp/template', {
        message_template: template,
        proposal_message_template: proposalTemplate,
        is_active: isActive,
      });
      setStatusData(res.data);
      setFeedback({ type: 'ok', text: 'Templates de mensagens do WhatsApp salvos com sucesso!' });
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.response?.data?.detail || 'Erro ao salvar template.' });
    } finally {
      setSavingTemplate(false);
    }
  };

  const handleTestSend = async () => {
    if (!testPhone.trim()) return;
    setTestingSend(true);
    setFeedback(null);
    try {
      const res = await api.post('/messaging/whatsapp/test-send', {
        recipient_phone: testPhone.trim(),
      });
      if (res.data?.sent) {
        setFeedback({ type: 'ok', text: `Mensagem de teste enviada para ${res.data.recipient_phone}!` });
      } else {
        setFeedback({
          type: 'err',
          text: res.data?.error || 'Não foi possível enviar a mensagem. Verifique se o QR Code está conectado.',
        });
      }
      await loadAll();
    } catch (err: any) {
      setFeedback({ type: 'err', text: err.response?.data?.detail || 'Falha no envio de teste.' });
    } finally {
      setTestingSend(false);
    }
  };

  if (loading) {
    return (
      <div className="p-12 text-center text-text-muted flex flex-col items-center gap-3">
        <RefreshCw className="w-7 h-7 animate-spin text-brand-primary" />
        <p>Carregando conexão WhatsApp...</p>
      </div>
    );
  }

  const isConnected = statusData?.status === 'CONNECTED';
  const bridgeOnline = statusData?.bridge_online !== false;
  const qrImageUrl = bridgeOnline && statusData?.qr_code_base64
    ? statusData.qr_code_base64.startsWith('data:image')
      ? statusData.qr_code_base64
      : `data:image/png;base64,${statusData.qr_code_base64}`
    : null;

  return (
    <div className="space-y-6">
      {feedback && (
        <div
          className={`p-4 rounded-xl border text-sm font-medium flex items-center gap-2.5 ${
            feedback.type === 'ok'
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300'
              : 'bg-rose-500/10 border-rose-500/30 text-rose-700 dark:text-rose-300'
          }`}
        >
          {feedback.type === 'ok' ? <CheckCircle2 className="w-5 h-5 shrink-0" /> : <AlertTriangle className="w-5 h-5 shrink-0" />}
          <span>{feedback.text}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Card 1: Conexão por QR Code */}
        <div className="bg-bg-surface border border-border-subtle rounded-2xl p-6 shadow-sm space-y-5">
          <div className="flex items-center justify-between border-b border-border-subtle pb-4">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-600">
                <QrCode className="w-6 h-6" />
              </div>
              <div>
                <h3 className="font-bold text-text-primary text-base">Conexão WhatsApp via QR Code</h3>
                <p className="text-xs text-text-muted">Pareie o número comercial da empresa para envio automático dos links cadastrais.</p>
              </div>
            </div>
            <span
              className={`px-3 py-1 rounded-full text-xs font-bold border ${
                isConnected
                  ? 'bg-emerald-500/10 text-emerald-600 border-emerald-500/20'
                  : statusData?.status === 'QR_READY'
                  ? 'bg-amber-500/10 text-amber-600 border-amber-500/20'
                  : 'bg-slate-500/10 text-slate-600 border-slate-500/20'
              }`}
            >
              {isConnected ? '● CONECTADO' : statusData?.status === 'QR_READY' ? '● AGUARDANDO LEITURA QR' : '○ DESCONECTADO'}
            </span>
          </div>

          {isConnected ? (
            <div className="p-5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 space-y-2">
              <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-300 font-bold text-sm">
                <Smartphone className="w-5 h-5" />
                <span>Aparelho Conectado: {statusData?.phone_number || 'Sessão Ativa'}</span>
              </div>
              {statusData?.profile_name && (
                <p className="text-xs text-text-muted">Perfil: <strong>{statusData.profile_name}</strong></p>
              )}
              {statusData?.last_connected_at && (
                <p className="text-xs text-text-muted">
                  Conectado desde: {new Date(statusData.last_connected_at).toLocaleString('pt-BR')}
                </p>
              )}
            </div>
          ) : qrImageUrl ? (
            <div className="flex flex-col items-center justify-center p-5 bg-bg-deep/50 border border-dashed border-border-subtle rounded-xl space-y-3 text-center">
              <div className="bg-white p-3 rounded-xl shadow-md border border-border-subtle">
                <img src={qrImageUrl} alt="WhatsApp QR Code" className="w-56 h-56 object-contain" />
              </div>
              <p className="text-xs text-text-muted max-w-sm">
                Abra o <strong>WhatsApp</strong> no celular da empresa ➔ toque em <strong>Aparelhos conectados</strong> ➔ <strong>Conectar um aparelho</strong> e aponte a câmera para o código acima.
              </p>
            </div>
          ) : !bridgeOnline ? (
            <div className="p-6 text-center border border-amber-500/30 bg-amber-500/10 rounded-xl text-amber-800 dark:text-amber-300 space-y-2">
              <AlertTriangle className="w-10 h-10 mx-auto text-amber-600" />
              <p className="text-sm font-bold">Serviço WhatsApp Bridge indisponível</p>
              <p className="text-xs">
                O container local <code>cerberus_whatsapp</code> (porta 3001) não está respondendo no momento. Verifique se ele está ativo no Docker e clique em Verificar Status.
              </p>
            </div>
          ) : (
            <div className="p-8 text-center border border-dashed border-border-subtle rounded-xl text-text-muted space-y-2">
              <QrCode className="w-12 h-12 mx-auto opacity-30" />
              <p className="text-sm font-medium text-text-primary">Nenhuma sessão ativa no momento</p>
              <p className="text-xs">Clique no botão abaixo para gerar o QR Code e conectar o número de WhatsApp.</p>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <Button
              onClick={handleGenerateQr}
              disabled={connecting}
              className="bg-emerald-600 hover:bg-emerald-700 text-white font-bold flex items-center gap-2"
            >
              <RefreshCw className={`w-4 h-4 ${connecting ? 'animate-spin' : ''}`} />
              {qrImageUrl ? 'Atualizar QR Code' : 'Gerar QR Code / Conectar'}
            </Button>
            <Button variant="outline" onClick={loadAll} disabled={connecting} className="flex items-center gap-1.5">
              Verificar Status
            </Button>
            {(isConnected || statusData?.status === 'QR_READY') && (
              <Button
                variant="outline"
                onClick={handleDisconnect}
                disabled={connecting}
                className="text-rose-600 border-rose-500/30 hover:bg-rose-500/10 flex items-center gap-1.5 ml-auto"
              >
                <PowerOff className="w-4 h-4" />
                Desconectar
              </Button>
            )}
          </div>

          {/* Disparo de Teste */}
          <div className="pt-4 border-t border-border-subtle space-y-2">
            <label className="block text-xs font-bold uppercase text-text-muted">Testar Envio de Mensagem WhatsApp</label>
            <div className="flex gap-2">
              <Input
                type="tel"
                placeholder="Ex: (65) 99999-9999"
                value={testPhone}
                onChange={e => setTestPhone(e.target.value)}
                className="flex-1 text-sm"
              />
              <Button
                onClick={handleTestSend}
                disabled={testingSend || !testPhone.trim()}
                variant="outline"
                className="flex items-center gap-1.5 font-semibold shrink-0"
              >
                <Send className="w-4 h-4 text-emerald-600" />
                {testingSend ? 'Enviando...' : 'Enviar Teste'}
              </Button>
            </div>
          </div>
        </div>

        {/* Card 2: Templates de Mensagens Automáticas (Proposta Comercial & Ficha Cadastral) */}
        <div className="bg-bg-surface border border-border-subtle rounded-2xl p-6 shadow-sm space-y-4">
          <div className="border-b border-border-subtle pb-4 space-y-3">
            <div>
              <h3 className="font-bold text-text-primary text-base">Mensagens Padrão do WhatsApp (Venda Express)</h3>
              <p className="text-xs text-text-muted mt-0.5">
                Personalize as mensagens automáticas enviadas junto ao PDF da Proposta Comercial e ao link da Ficha Cadastral.
              </p>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setTemplateTab('PROPOSAL')}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                  templateTab === 'PROPOSAL'
                    ? 'bg-emerald-600 text-white shadow-sm'
                    : 'bg-bg-deep text-text-muted hover:text-text-primary border border-border-subtle'
                }`}
              >
                1. Envio de Proposta Comercial (PDF)
              </button>
              <button
                type="button"
                onClick={() => setTemplateTab('ONBOARDING')}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                  templateTab === 'ONBOARDING'
                    ? 'bg-brand-primary text-white shadow-sm'
                    : 'bg-bg-deep text-text-muted hover:text-text-primary border border-border-subtle'
                }`}
              >
                2. Link da Ficha Cadastral (Venda Ganha)
              </button>
            </div>
          </div>

          {templateTab === 'PROPOSAL' ? (
            <>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-text-primary">
                  Legenda enviada junto ao arquivo PDF da Proposta Comercial
                </label>
                <textarea
                  rows={8}
                  value={proposalTemplate}
                  onChange={e => setProposalTemplate(e.target.value)}
                  className="w-full p-3 rounded-xl border border-border-subtle bg-bg-deep/40 text-text-primary text-sm font-mono focus:border-brand-primary outline-none resize-y"
                />
              </div>

              <div className="p-3 rounded-xl bg-bg-deep/60 border border-border-subtle text-xs space-y-1">
                <p className="font-bold text-text-primary">Variáveis disponíveis (Proposta):</p>
                <p className="text-text-muted font-mono">
                  {'{{cliente}}'} · {'{{numero_proposta}}'} · {'{{equipe_venda}}'} · {'{{vendedor}}'} · {'{{valor_venda}}'} · {'{{valor_mensal}}'} · {'{{valor_total}}'} · {'{{forma_pagamento}}'} · {'{{observacoes}}'}
                </p>
              </div>
            </>
          ) : (
            <>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-text-primary">
                  Texto enviado com o link da Ficha Cadastral (quando a venda é confirmada como Ganha)
                </label>
                <textarea
                  rows={8}
                  value={template}
                  onChange={e => setTemplate(e.target.value)}
                  className="w-full p-3 rounded-xl border border-border-subtle bg-bg-deep/40 text-text-primary text-sm font-mono focus:border-brand-primary outline-none resize-y"
                />
              </div>

              <div className="p-3 rounded-xl bg-bg-deep/60 border border-border-subtle text-xs space-y-1">
                <p className="font-bold text-text-primary">Variáveis disponíveis (Ficha Cadastral):</p>
                <p className="text-text-muted font-mono">
                  {'{{cliente}}'} · {'{{numero_proposta}}'} · {'{{equipe_venda}}'} · {'{{vendedor}}'} · {'{{valor_total}}'} · {'{{link_ficha_cadastral}}'}
                </p>
              </div>
            </>
          )}

          <div className="flex items-center justify-between pt-2">
            <label className="flex items-center gap-2 text-xs font-semibold text-text-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={isActive}
                onChange={e => setIsActive(e.target.checked)}
                className="rounded border-border-subtle text-emerald-600 focus:ring-emerald-500/30"
              />
              Envio automático via WhatsApp habilitado
            </label>

            <Button
              onClick={handleSaveTemplate}
              disabled={savingTemplate}
              className="bg-brand-primary hover:bg-brand-primary/90 text-white font-bold flex items-center gap-2"
            >
              <Save className="w-4 h-4" />
              {savingTemplate ? 'Salvando...' : 'Salvar Mensagens'}
            </Button>
          </div>
        </div>
      </div>

      {/* Histórico de Envios WhatsApp */}
      <div className="bg-bg-surface border border-border-subtle rounded-2xl p-6 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-text-primary text-base flex items-center gap-2">
            <Clock className="w-4 h-4 text-brand-primary" />
            Histórico de Envios WhatsApp ({logs.length})
          </h3>
        </div>

        {logs.length === 0 ? (
          <p className="text-sm text-text-muted py-6 text-center">Nenhum disparo de WhatsApp registrado ainda.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-text-muted uppercase">
                  <th className="py-2.5 px-3">Data</th>
                  <th className="py-2.5 px-3">Destinatário</th>
                  <th className="py-2.5 px-3">Ação</th>
                  <th className="py-2.5 px-3">Solicitante</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Detalhe</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {logs.map(l => (
                  <tr key={l.id}>
                    <td className="py-2.5 px-3 font-mono text-text-muted">
                      {new Date(l.created_at).toLocaleString('pt-BR')}
                    </td>
                    <td className="py-2.5 px-3 font-bold text-text-primary">{l.recipient_phone}</td>
                    <td className="py-2.5 px-3 text-text-secondary">{l.action_key}</td>
                    <td className="py-2.5 px-3 text-text-secondary">{l.requested_by_user_name}</td>
                    <td className="py-2.5 px-3">
                      {(() => {
                        const ds = l.delivery_status || l.status;
                        const badgeClass =
                          ds === 'READ'
                            ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300'
                            : ds === 'DELIVERED'
                            ? 'bg-emerald-500/15 text-emerald-600'
                            : ds === 'SERVER_ACK' || ds === 'SENT'
                            ? 'bg-amber-500/15 text-amber-700'
                            : ds === 'NO_WHATSAPP'
                            ? 'bg-rose-600 text-white'
                            : 'bg-rose-500/10 text-rose-600';
                        const badgeLabel =
                          ds === 'READ'
                            ? '✓✓ LIDO'
                            : ds === 'DELIVERED'
                            ? '✓✓ ENTREGUE'
                            : ds === 'SERVER_ACK' || ds === 'SENT'
                            ? '✓ ENVIADO'
                            : ds === 'NO_WHATSAPP'
                            ? 'SEM WHATSAPP'
                            : ds;
                        return <span className={`px-2 py-0.5 rounded font-bold text-[10px] ${badgeClass}`}>{badgeLabel}</span>;
                      })()}
                    </td>
                    <td className="py-2.5 px-3 text-text-muted max-w-xs truncate" title={l.error_message || l.message_body}>
                      {l.error_message || l.message_body}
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

export default WhatsAppConfigTab;
