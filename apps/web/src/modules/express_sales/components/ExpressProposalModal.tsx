import React, { useState, useEffect, useRef } from 'react';
import {
  X,
  Download,
  Printer,
  Send,
  MessageCircle,
  Mail,
  FileText,
  Loader2,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  RotateCcw,
  Pencil,
} from 'lucide-react';
import { api, resolveHtmlMediaUrls } from '../../../services/api';
import { Button } from '../../../components/ui/Button';
import { Input } from '../../../components/ui/Input';

interface ProposalPreviewResponse {
  numero_proposta: string;
  filename: string;
  template_id: string;
  template_nome: string;
  html: string;
  default_whatsapp?: string;
  default_email?: string;
  summary?: {
    cliente?: string;
    numero_proposta?: string;
    vendedor?: string;
    equipe_venda?: string;
    empresa?: string;
    valor_venda?: string;
    valor_instalacao?: string;
    valor_mensal?: string;
    has_venda?: boolean;
    has_instalacao?: boolean;
    has_recorrencia?: boolean;
    valor_total?: string;
    resumo_comercial?: string;
    forma_pagamento?: string;
    observacoes?: string;
  };
}

interface ExpressProposalModalProps {
  isOpen: boolean;
  budgetId: string;
  initialWhatsapp?: string;
  initialEmail?: string;
  onClose: () => void;
  onNoDocumentRule?: () => void;
  onSentSuccess?: (data: any) => void;
}

export const ExpressProposalModal: React.FC<ExpressProposalModalProps> = ({
  isOpen,
  budgetId,
  initialWhatsapp = '',
  initialEmail = '',
  onClose,
  onNoDocumentRule,
  onSentSuccess,
}) => {
  const iframeRef = useRef<HTMLIFrameElement>(null);

  const [loadingPreview, setLoadingPreview] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [previewData, setPreviewData] = useState<ProposalPreviewResponse | null>(null);

  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [sending, setSending] = useState(false);

  const [resumoComercial, setResumoComercial] = useState('');
  const [defaultResumoComercial, setDefaultResumoComercial] = useState('');
  const [sendWhatsapp, setSendWhatsapp] = useState(false);
  const [recipientWhatsapp, setRecipientWhatsapp] = useState('');
  const [sendEmail, setSendEmail] = useState(false);
  const [recipientEmail, setRecipientEmail] = useState('');
  const [customNote, setCustomNote] = useState('');

  const [dispatchFeedback, setDispatchFeedback] = useState<{
    type: 'success' | 'partial' | 'error';
    title: string;
    details: string[];
  } | null>(null);

  const loadPreview = async () => {
    if (!budgetId) return;
    setLoadingPreview(true);
    setPreviewError('');
    setDispatchFeedback(null);
    try {
      const res = await api.get(`/sales-budgets/express/${budgetId}/proposal-preview`);
      const data: ProposalPreviewResponse = res.data;
      const hydratedHtml = resolveHtmlMediaUrls(data.html || '');
      setPreviewData({ ...data, html: hydratedHtml });

      const initialSummary = (data.summary?.resumo_comercial || data.summary?.valor_total || '').trim();
      setDefaultResumoComercial(initialSummary);
      setResumoComercial(initialSummary);

      const prefPhone = (data.default_whatsapp || initialWhatsapp || '').trim();
      const prefEmail = (data.default_email || initialEmail || '').trim();
      setRecipientWhatsapp(prefPhone);
      setRecipientEmail(prefEmail);
      setSendWhatsapp(Boolean(prefPhone));
      setSendEmail(Boolean(prefEmail));
      setCustomNote('');
    } catch (err: any) {
      const detail = String(err.response?.data?.detail || err.message || 'Erro ao carregar prévia da proposta.');
      if (detail.includes('NO_DOCUMENT_RULE')) {
        onClose();
        onNoDocumentRule?.();
        return;
      }
      setPreviewError(detail);
    } finally {
      setLoadingPreview(false);
    }
  };

  useEffect(() => {
    if (isOpen && budgetId) {
      loadPreview();
    }
  }, [isOpen, budgetId]);

  if (!isOpen) return null;

  const isValidEmail = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim());
  const isValidPhone = (v: string) => v.replace(/\D/g, '').length >= 10;

  const handleDownloadPdfOnly = async () => {
    if (!budgetId) return;
    setDownloadingPdf(true);
    setDispatchFeedback(null);
    try {
      const res = await api.get(`/sales-budgets/express/${budgetId}/proposal-pdf`, {
        responseType: 'blob',
      });
      const blob = new Blob([res.data], { type: 'application/pdf' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', previewData?.filename || `Proposta_Comercial_${budgetId.slice(0, 8)}.pdf`);
      document.body.appendChild(link);
      link.click();
      link.parentNode?.removeChild(link);
      window.URL.revokeObjectURL(url);
      setDispatchFeedback({
        type: 'success',
        title: 'PDF gerado com sucesso (sem envio ao cliente)',
        details: [`Arquivo "${previewData?.filename || 'Proposta_Comercial.pdf'}" baixado no seu computador.`],
      });
    } catch (err: any) {
      setDispatchFeedback({
        type: 'error',
        title: 'Falha ao gerar o PDF da proposta',
        details: [err.response?.data?.detail || 'Não foi possível gerar o PDF no servidor.'],
      });
    } finally {
      setDownloadingPdf(false);
    }
  };

  const handlePrintPreview = () => {
    if (iframeRef.current?.contentWindow) {
      iframeRef.current.contentWindow.focus();
      iframeRef.current.contentWindow.print();
      return;
    }
    if (previewData?.html) {
      const w = window.open('', '_blank');
      if (w) {
        w.document.write(previewData.html);
        w.document.close();
        setTimeout(() => w.print(), 350);
      }
    }
  };

  const handleSendProposal = async () => {
    setDispatchFeedback(null);

    if (!sendWhatsapp && !sendEmail) {
      setDispatchFeedback({
        type: 'error',
        title: 'Selecione ao menos um canal de envio',
        details: ['Marque WhatsApp, E-mail ou ambos (ou utilize o botão "Baixar PDF" se desejar apenas gerar o arquivo).'],
      });
      return;
    }

    if (sendWhatsapp && !isValidPhone(recipientWhatsapp)) {
      setDispatchFeedback({
        type: 'error',
        title: 'WhatsApp inválido',
        details: ['Informe o DDD + número do cliente (ex: 65 99999-9999).'],
      });
      return;
    }

    if (sendEmail && !isValidEmail(recipientEmail)) {
      setDispatchFeedback({
        type: 'error',
        title: 'E-mail inválido',
        details: ['Informe um endereço de e-mail válido para o cliente.'],
      });
      return;
    }

    setSending(true);
    try {
      const res = await api.post(`/sales-budgets/express/${budgetId}/send-proposal`, {
        send_whatsapp: sendWhatsapp,
        recipient_whatsapp: sendWhatsapp ? recipientWhatsapp.trim() : null,
        send_email: sendEmail,
        recipient_email: sendEmail ? recipientEmail.trim() : null,
        resumo_comercial: resumoComercial.trim() || defaultResumoComercial || null,
        custom_note: customNote.trim() || null,
        frontend_origin: typeof window !== 'undefined' ? window.location.origin : null,
      });

      const data = res.data;
      const details: string[] = [];
      let okCount = 0;
      let failCount = 0;

      if (sendWhatsapp && data?.whatsapp_dispatch) {
        if (data.whatsapp_dispatch.sent) {
          okCount++;
          details.push(
            `WhatsApp: PDF enviado com sucesso para ${data.whatsapp_dispatch.recipient_phone || recipientWhatsapp}.`
          );
        } else {
          failCount++;
          details.push(`WhatsApp falhou: ${data.whatsapp_dispatch.error || 'Não foi possível entregar.'}`);
        }
      }

      if (sendEmail && data?.email_dispatch) {
        if (data.email_dispatch.dispatched) {
          okCount++;
          const senderInfo = data.email_dispatch.sender_email
            ? ` (remetente: ${data.email_dispatch.sender_email})`
            : '';
          details.push(
            `E-mail: Proposta em PDF enviada para ${data.email_dispatch.recipient_email || recipientEmail}${senderInfo}.`
          );
        } else {
          failCount++;
          details.push(`E-mail falhou: ${data.email_dispatch.error || 'Falha no servidor SMTP.'}`);
        }
      }

      if (okCount > 0 && failCount === 0) {
        setDispatchFeedback({
          type: 'success',
          title: 'Proposta Comercial gerada e enviada com sucesso!',
          details,
        });
        onSentSuccess?.(data);
      } else if (okCount > 0 && failCount > 0) {
        setDispatchFeedback({
          type: 'partial',
          title: 'Envio concluído parcialmente (verifique um dos canais)',
          details,
        });
        onSentSuccess?.(data);
      } else {
        setDispatchFeedback({
          type: 'error',
          title: 'Não foi possível enviar a proposta',
          details: details.length > 0 ? details : [data?.message || 'Verifique os contatos informados.'],
        });
      }
    } catch (err: any) {
      setDispatchFeedback({
        type: 'error',
        title: 'Erro ao enviar proposta ao cliente',
        details: [err.response?.data?.detail || err.message || 'Falha ao comunicar com o servidor.'],
      });
    } finally {
      setSending(false);
    }
  };

  const summary = previewData?.summary;
  const isResumoEdited = resumoComercial.trim() !== defaultResumoComercial.trim();

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-slate-950/80 backdrop-blur-sm p-3 sm:p-5">
      <div className="bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 border border-slate-200 dark:border-slate-700 rounded-2xl shadow-2xl w-full max-w-7xl h-[92vh] flex flex-col overflow-hidden">
        {/* Header (100% Opaque) */}
        <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-4 border-b border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 shrink-0">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-sky-50 dark:bg-sky-950/60 text-sky-700 dark:text-sky-300 border border-sky-200/70 dark:border-sky-800">
              <FileText className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                  Proposta Comercial {previewData?.numero_proposta ? `— ${previewData.numero_proposta}` : ''}
                </h2>
                {previewData?.template_nome && (
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-sky-100 text-sky-800 dark:bg-sky-900/60 dark:text-sky-200 border border-sky-200 dark:border-sky-700">
                    Modelo: {previewData.template_nome}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Confira o documento abaixo. Você pode apenas baixar/imprimir o PDF ou enviá-lo direto ao cliente por WhatsApp e/ou E-mail.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-lg text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
            title="Fechar"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        {loadingPreview ? (
          <div className="flex-1 flex flex-col items-center justify-center gap-3 bg-white dark:bg-slate-900 text-slate-600 dark:text-slate-300">
            <Loader2 className="w-9 h-9 animate-spin text-sky-600" />
            <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">Renderizando Proposta Comercial...</p>
          </div>
        ) : previewError ? (
          <div className="flex-1 flex flex-col items-center justify-center p-6 sm:p-8 overflow-y-auto bg-white dark:bg-slate-900">
            <div className="max-w-2xl w-full flex flex-col items-center text-center space-y-4">
              <div className="p-3 rounded-2xl bg-amber-100 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 border border-amber-300 dark:border-amber-800">
                <AlertTriangle className="w-10 h-10" />
              </div>
              <h3 className="text-base font-bold text-slate-900 dark:text-white">
                Emissão da Proposta Bloqueada por Regra Comercial / Estoque ERP
              </h3>
              <div className="w-full text-left text-xs sm:text-sm text-slate-800 dark:text-slate-200 bg-amber-50 dark:bg-amber-950/40 border border-amber-300 dark:border-amber-800 rounded-xl p-4 whitespace-pre-line leading-relaxed max-h-[50vh] overflow-y-auto">
                {previewError}
              </div>
              <div className="flex items-center gap-3 pt-2">
                <Button variant="outline" onClick={loadPreview} className="flex items-center gap-2">
                  <RefreshCw className="w-4 h-4" />
                  Verificar Novamente
                </Button>
                <Button onClick={onClose}>Fechar e Ajustar Itens</Button>
              </div>
            </div>
          </div>
        ) : (
          <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0 overflow-hidden bg-white dark:bg-slate-900">
            {/* Left Panel: Live Proposal Preview + Standalone PDF/Print */}
            <div className="lg:col-span-7 xl:col-span-8 flex flex-col min-h-0 border-b lg:border-b-0 lg:border-r border-slate-200 dark:border-slate-700 bg-slate-200 dark:bg-slate-950">
              <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 bg-slate-50 dark:bg-slate-800 border-b border-slate-200 dark:border-slate-700 shrink-0">
                <span className="text-xs font-semibold text-slate-700 dark:text-slate-200 flex items-center gap-1.5">
                  <FileText className="w-4 h-4 text-sky-600 dark:text-sky-400" />
                  Pré-visualização A4 ({previewData?.filename || 'Proposta_Comercial.pdf'})
                </span>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={handlePrintPreview}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-900 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 transition-all shadow-xs cursor-pointer"
                  >
                    <Printer className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                    Imprimir
                  </button>

                  <button
                    type="button"
                    onClick={handleDownloadPdfOnly}
                    disabled={downloadingPdf}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-bold bg-slate-800 hover:bg-slate-900 dark:bg-slate-700 dark:hover:bg-slate-600 text-white transition-all shadow-xs disabled:opacity-50 cursor-pointer"
                  >
                    {downloadingPdf ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Download className="w-3.5 h-3.5" />
                    )}
                    {downloadingPdf ? 'Gerando PDF...' : 'Apenas Gerar / Baixar PDF'}
                  </button>
                </div>
              </div>

              <div className="flex-1 min-h-[320px] overflow-hidden">
                {previewData?.html && (
                  <iframe
                    ref={iframeRef}
                    title="Pré-visualização da Proposta Comercial"
                    srcDoc={previewData.html}
                    className="w-full h-full border-0 bg-slate-200"
                  />
                )}
              </div>
            </div>

            {/* Right Panel: Send to Client Controls (100% Solid Opaque Background) */}
            <div className="lg:col-span-5 xl:col-span-4 flex flex-col min-h-0 overflow-y-auto bg-slate-50 dark:bg-slate-900 p-5 space-y-4">
              {/* Summary & Editable Commercial Summary Box */}
              {summary && (
                <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 p-4 space-y-3 text-xs shadow-xs">
                  <div className="space-y-1 border-b border-slate-100 dark:border-slate-700 pb-2.5">
                    <div className="font-bold text-slate-900 dark:text-white text-sm truncate" title={summary.cliente}>
                      {summary.cliente || 'Cliente'}
                    </div>
                    <div className="flex items-center justify-between gap-2 text-slate-500 dark:text-slate-400">
                      <span>Equipe / Consultor:</span>
                      <span className="font-semibold text-slate-700 dark:text-slate-200 text-right">
                        {summary.equipe_venda} • {summary.vendedor}
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2 text-slate-500 dark:text-slate-400">
                      <span>Condição de Pagamento:</span>
                      <span className="font-semibold text-slate-700 dark:text-slate-200 text-right">
                        {summary.forma_pagamento}
                      </span>
                    </div>
                  </div>

                  {/* Breakdown separado por Tipo de Kit */}
                  <div className="space-y-1.5">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 block">
                      Valores por Tipo de Kit
                    </span>
                    <div className="grid grid-cols-1 gap-1.5">
                      {summary.has_venda && (
                        <div className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-slate-50 dark:bg-slate-900/70 border border-slate-200/80 dark:border-slate-700">
                          <span className="text-slate-600 dark:text-slate-300 font-medium">Venda de Equipamentos:</span>
                          <span className="font-bold text-slate-900 dark:text-white font-mono">{summary.valor_venda}</span>
                        </div>
                      )}
                      {summary.has_instalacao && (
                        <div className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-amber-50/80 dark:bg-amber-950/30 border border-amber-200/80 dark:border-amber-800/60">
                          <span className="text-amber-900 dark:text-amber-200 font-medium">Instalação (Única):</span>
                          <span className="font-bold text-amber-800 dark:text-amber-300 font-mono">{summary.valor_instalacao}</span>
                        </div>
                      )}
                      {summary.has_recorrencia && (
                        <div className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-emerald-50/80 dark:bg-emerald-950/30 border border-emerald-200/80 dark:border-emerald-800/60">
                          <span className="text-emerald-900 dark:text-emerald-200 font-medium">Recorrência Mensal:</span>
                          <span className="font-bold text-emerald-700 dark:text-emerald-300 font-mono">{summary.valor_mensal}</span>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Resumo Comercial Editável pelo Consultor */}
                  <div className="space-y-1.5 pt-1">
                    <div className="flex items-center justify-between gap-2">
                      <label className="text-xs font-bold text-slate-800 dark:text-slate-100 flex items-center gap-1.5">
                        <Pencil className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                        Resumo Comercial (editável)
                      </label>
                      {isResumoEdited && (
                        <button
                          type="button"
                          onClick={() => setResumoComercial(defaultResumoComercial)}
                          className="inline-flex items-center gap-1 text-[11px] font-semibold text-sky-700 dark:text-sky-400 hover:underline cursor-pointer"
                          title="Restaurar resumo calculado automaticamente"
                        >
                          <RotateCcw className="w-3 h-3" />
                          Restaurar padrão
                        </button>
                      )}
                    </div>
                    <textarea
                      rows={2}
                      value={resumoComercial}
                      onChange={(e) => setResumoComercial(e.target.value)}
                      placeholder="Resumo dos valores enviado na mensagem ao cliente..."
                      className="w-full px-3 py-2 rounded-lg border border-emerald-300 dark:border-emerald-700 bg-emerald-50/40 dark:bg-slate-900 text-slate-900 dark:text-slate-100 font-semibold text-xs leading-relaxed focus:border-emerald-600 focus:ring-2 focus:ring-emerald-500/20 outline-none resize-y"
                    />
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      Este texto preenche o resumo comercial enviado ao cliente no WhatsApp e no E-mail.
                    </p>
                  </div>
                </div>
              )}

              {/* Dispatch Channels */}
              <div className="space-y-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-white">Enviar Proposta ao Cliente</h3>
                  <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">
                    Escolha WhatsApp, E-mail ou os dois canais para enviar o PDF oficial da proposta agora.
                  </p>
                </div>

                {/* WhatsApp Channel Card */}
                <div
                  className={`rounded-xl border p-3.5 transition-all space-y-2.5 shadow-xs ${
                    sendWhatsapp
                      ? 'border-emerald-500 bg-white dark:bg-slate-800 ring-1 ring-emerald-500/20'
                      : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800'
                  }`}
                >
                  <label className="flex items-center justify-between cursor-pointer">
                    <span className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                      <MessageCircle className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
                      Enviar por WhatsApp (PDF + Mensagem)
                    </span>
                    <input
                      type="checkbox"
                      checked={sendWhatsapp}
                      onChange={e => setSendWhatsapp(e.target.checked)}
                      className="w-4 h-4 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500/30 cursor-pointer"
                    />
                  </label>

                  {sendWhatsapp && (
                    <div className="space-y-1 pt-1">
                      <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                        Número do WhatsApp do Cliente (com DDD)
                      </label>
                      <Input
                        type="tel"
                        placeholder="Ex: (65) 99999-9999"
                        value={recipientWhatsapp}
                        onChange={e => setRecipientWhatsapp(e.target.value)}
                        className="text-sm bg-white dark:bg-slate-900 text-slate-900 dark:text-white border-slate-300 dark:border-slate-600"
                      />
                    </div>
                  )}
                </div>

                {/* Email Channel Card */}
                <div
                  className={`rounded-xl border p-3.5 transition-all space-y-2.5 shadow-xs ${
                    sendEmail
                      ? 'border-sky-500 bg-white dark:bg-slate-800 ring-1 ring-sky-500/20'
                      : 'border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800'
                  }`}
                >
                  <label className="flex items-center justify-between cursor-pointer">
                    <span className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                      <Mail className="w-4 h-4 text-sky-600 dark:text-sky-400" />
                      Enviar por E-mail (PDF em Anexo)
                    </span>
                    <input
                      type="checkbox"
                      checked={sendEmail}
                      onChange={e => setSendEmail(e.target.checked)}
                      className="w-4 h-4 rounded border-slate-300 text-sky-600 focus:ring-sky-500/30 cursor-pointer"
                    />
                  </label>

                  {sendEmail && (
                    <div className="space-y-1 pt-1">
                      <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                        E-mail do Cliente
                      </label>
                      <Input
                        type="email"
                        placeholder="cliente@empresa.com.br"
                        value={recipientEmail}
                        onChange={e => setRecipientEmail(e.target.value)}
                        className="text-sm bg-white dark:bg-slate-900 text-slate-900 dark:text-white border-slate-300 dark:border-slate-600"
                      />
                      <p className="text-[11px] text-slate-500 dark:text-slate-400">
                        Utiliza o trigger <code className="font-mono text-slate-700 dark:text-slate-200">express_sale.send_proposal</code> e o remetente SMTP configurado nele.
                      </p>
                    </div>
                  )}
                </div>

                {/* Optional Complementary Note */}
                <div className="space-y-1">
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Mensagem / Observação complementar no envio (opcional)
                  </label>
                  <textarea
                    rows={2}
                    value={customNote}
                    onChange={e => setCustomNote(e.target.value)}
                    placeholder="Ex: Condição especial válida até sexta-feira..."
                    className="w-full px-3 py-2 rounded-xl border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-900 dark:text-white placeholder:text-slate-400 text-xs focus:border-sky-600 outline-none resize-none shadow-xs"
                  />
                </div>
              </div>

              {/* Feedback Banner */}
              {dispatchFeedback && (
                <div
                  className={`rounded-xl border p-3.5 text-xs space-y-1.5 ${
                    dispatchFeedback.type === 'success'
                      ? 'bg-emerald-50 dark:bg-emerald-950/60 border-emerald-300 dark:border-emerald-700 text-emerald-900 dark:text-emerald-200'
                      : dispatchFeedback.type === 'partial'
                      ? 'bg-amber-50 dark:bg-amber-950/60 border-amber-300 dark:border-amber-700 text-amber-900 dark:text-amber-200'
                      : 'bg-rose-50 dark:bg-rose-950/60 border-rose-300 dark:border-rose-700 text-rose-800 dark:text-rose-200'
                  }`}
                >
                  <div className="flex items-center gap-1.5 font-bold">
                    {dispatchFeedback.type === 'success' ? (
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 shrink-0" />
                    )}
                    <span>{dispatchFeedback.title}</span>
                  </div>
                  <ul className="list-disc pl-5 space-y-0.5">
                    {dispatchFeedback.details.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Action Buttons */}
              <div className="pt-3 mt-auto space-y-2.5 border-t border-slate-200 dark:border-slate-700">
                <button
                  type="button"
                  onClick={handleSendProposal}
                  disabled={sending || (!sendWhatsapp && !sendEmail)}
                  className="w-full inline-flex items-center justify-center gap-2 px-4 py-3 rounded-xl text-sm font-bold text-white bg-emerald-600 hover:bg-emerald-700 transition-all shadow-sm disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer"
                >
                  {sending ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Send className="w-4 h-4" />
                  )}
                  {sending
                    ? 'Gerando PDF e Enviando...'
                    : sendWhatsapp && sendEmail
                    ? 'Gerar PDF e Enviar (WhatsApp + E-mail)'
                    : sendWhatsapp
                    ? 'Gerar PDF e Enviar por WhatsApp'
                    : sendEmail
                    ? 'Gerar PDF e Enviar por E-mail'
                    : 'Selecione um Canal para Enviar'}
                </button>

                <button
                  type="button"
                  onClick={handleDownloadPdfOnly}
                  disabled={downloadingPdf || sending}
                  className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-xs font-semibold border border-slate-300 dark:border-slate-600 bg-white dark:bg-slate-800 hover:bg-slate-100 dark:hover:bg-slate-700 text-slate-800 dark:text-slate-100 transition-all disabled:opacity-50 cursor-pointer"
                >
                  {downloadingPdf ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Download className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                  )}
                  Apenas Baixar PDF (Sem Enviar ao Cliente)
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
