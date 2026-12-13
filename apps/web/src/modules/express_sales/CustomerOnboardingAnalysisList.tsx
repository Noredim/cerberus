import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  ShieldCheck,
  Search,
  RefreshCw,
  Eye,
  FileText,
  ExternalLink,
  CheckCircle2,
  XCircle,
  Clock,
  Send,
  Mail,
  MessageCircle,
  Loader2,
  AlertTriangle,
  Building2,
  ArrowUpRight,
  Copy,
  Check,
  UploadCloud,
  Plus,
  Trash2,
} from 'lucide-react';
import { api, resolveMediaUrl } from '../../services/api';
import { useAuth } from '../../contexts/AuthContext';
import { Button } from '../../components/ui/Button';
import Modal from '../../components/modals/Modal';
import { FichaCadastralDataViewer } from './components/FichaCadastralDataViewer';

type ReviewStage =
  | 'TODAS'
  | 'AGUARDANDO_ANALISE'
  | 'ACESSADA_CLIENTE'
  | 'ENVIADA'
  | 'APROVADA'
  | 'RECUSADA';

interface OnboardingAttachment {
  id: string;
  doc_key: string;
  doc_label: string;
  file_name: string;
  file_url: string;
  file_size?: number;
  uploaded_at?: string;
  source?: 'CLIENT' | 'ANALYST' | string;
  uploaded_by?: string | null;
}

interface OnboardingReviewItem {
  link_id: string;
  budget_id: string;
  numero_orcamento: string;
  budget_status: string;
  valor_total: number;
  vendedor_nome: string;
  cliente_nome: string;
  cliente_documento: string;
  stage: Exclude<ReviewStage, 'TODAS'>;
  onboarding_link: {
    id: string;
    token: string;
    public_url: string;
    status: string;
    recipient_whatsapp?: string | null;
    recipient_email?: string | null;
    whatsapp_sent_at?: string | null;
    email_sent_at?: string | null;
    whatsapp_delivery?: {
      status: string;
      delivery_status?: string;
      recipient_phone?: string;
      error_message?: string | null;
      sent_at?: string | null;
      delivered_at?: string | null;
      read_at?: string | null;
    } | null;
    email_delivery?: {
      status: string;
      recipient_email?: string;
      error_message?: string | null;
      sent_at?: string | null;
    } | null;
    first_opened_at?: string | null;
    last_opened_at?: string | null;
    open_count: number;
    prefill_data?: Record<string, any> | null;
    submitted_data?: Record<string, any> | null;
    attachments: OnboardingAttachment[];
    submitted_at?: string | null;
    approved_at?: string | null;
    approved_by_name?: string | null;
    rejected_at?: string | null;
    rejected_by_name?: string | null;
    rejection_reason?: string | null;
    review_notes?: string | null;
    created_at?: string | null;
  };
}

interface ReviewSummary {
  total: number;
  enviadas: number;
  acessadas: number;
  aguardando_analise: number;
  aprovadas: number;
  recusadas: number;
}

const STAGE_META: Record<
  Exclude<ReviewStage, 'TODAS'>,
  { label: string; badgeClass: string; icon: React.ComponentType<{ className?: string }> }
> = {
  AGUARDANDO_ANALISE: {
    label: 'Preenchida • Aguardando Análise',
    badgeClass: 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30',
    icon: Clock,
  },
  ACESSADA_CLIENTE: {
    label: 'Acessada pelo Cliente',
    badgeClass: 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30',
    icon: Eye,
  },
  ENVIADA: {
    label: 'Solicitação Enviada',
    badgeClass: 'bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30',
    icon: Send,
  },
  APROVADA: {
    label: 'Confirmada / Aprovada',
    badgeClass: 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30',
    icon: CheckCircle2,
  },
  RECUSADA: {
    label: 'Recusada / Pendência',
    badgeClass: 'bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30',
    icon: XCircle,
  },
};

const fmtCurrency = (val: number) =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(val || 0));

export const CustomerOnboardingAnalysisList: React.FC = () => {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const { user, activeCompanyId } = useAuth();

  const [items, setItems] = useState<OnboardingReviewItem[]>([]);
  const [summary, setSummary] = useState<ReviewSummary>({
    total: 0,
    enviadas: 0,
    acessadas: 0,
    aguardando_analise: 0,
    aprovadas: 0,
    recusadas: 0,
  });
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [search, setSearch] = useState('');
  const [activeStage, setActiveStage] = useState<ReviewStage>('TODAS');

  const [selectedItem, setSelectedItem] = useState<OnboardingReviewItem | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Decision Modals
  const [isApproveModalOpen, setIsApproveModalOpen] = useState(false);
  const [approveNotes, setApproveNotes] = useState('');
  const [approving, setApproving] = useState(false);

  const [isRejectModalOpen, setIsRejectModalOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const [rejectError, setRejectError] = useState('');
  const [rejecting, setRejecting] = useState(false);

  // Analyst Multi-Document Upload State
  const [pendingUploads, setPendingUploads] = useState<Array<{ id: string; docLabel: string; file: File | null }>>([
    { id: 'doc-1', docLabel: '', file: null },
  ]);
  const [uploadingDocs, setUploadingDocs] = useState(false);
  const [uploadDocsError, setUploadDocsError] = useState('');
  const [uploadDocsSuccess, setUploadDocsSuccess] = useState('');

  const isAnalista = Boolean(user?.is_analista_cadastro);

  const fetchReviews = async (checkBounces = false) => {
    if (!isAnalista) {
      setLoading(false);
      return;
    }
    if (checkBounces) setRefreshing(true);
    else setLoading(true);
    setError('');

    try {
      const res = await api.get('/sales-budgets/express/onboarding-reviews', {
        params: checkBounces ? { check_bounces: true } : undefined,
      });
      const loadedItems: OnboardingReviewItem[] = res.data?.items || [];
      setItems(loadedItems);
      if (res.data?.summary) {
        setSummary(res.data.summary);
      }

      // Sync currently opened modal item or auto-open from URL ?budgetId=...
      const urlBudgetId = searchParams.get('budgetId');
      if (urlBudgetId) {
        const match = loadedItems.find((it) => String(it.budget_id) === String(urlBudgetId));
        if (match) {
          setSelectedItem(match);
        }
      } else if (selectedItem) {
        const updated = loadedItems.find((it) => it.link_id === selectedItem.link_id);
        if (updated) setSelectedItem(updated);
      }
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Não foi possível carregar as solicitações de análise cadastral.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchReviews(false);
  }, [activeCompanyId, isAnalista]);

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((item) => {
      if (activeStage !== 'TODAS' && item.stage !== activeStage) return false;
      if (!q) return true;
      return (
        (item.cliente_nome || '').toLowerCase().includes(q) ||
        (item.cliente_documento || '').toLowerCase().includes(q) ||
        (item.numero_orcamento || '').toLowerCase().includes(q) ||
        (item.vendedor_nome || '').toLowerCase().includes(q)
      );
    });
  }, [items, activeStage, search]);

  const handleOpenDetail = (item: OnboardingReviewItem) => {
    setSelectedItem(item);
    setSearchParams({ budgetId: item.budget_id }, { replace: true });
  };

  const handleCloseDetail = () => {
    setSelectedItem(null);
    setPendingUploads([{ id: `doc-${Date.now()}`, docLabel: '', file: null }]);
    setUploadDocsError('');
    setUploadDocsSuccess('');
    if (searchParams.has('budgetId')) {
      searchParams.delete('budgetId');
      setSearchParams(searchParams, { replace: true });
    }
  };

  const ALLOWED_ANALYST_EXTS = ['.png', '.jpg', '.jpeg', '.docx', '.xlsx', '.pdf'];

  const handleOpenAttachment = async (att: OnboardingAttachment) => {
    const rawUrl = att.file_url || '';
    if (rawUrl.startsWith('/sales-budgets/onboarding-attachments/')) {
      try {
        const res = await api.get(rawUrl, { responseType: 'blob' });
        const blobUrl = URL.createObjectURL(res.data);
        const a = document.createElement('a');
        a.href = blobUrl;
        const lowerName = (att.file_name || '').toLowerCase();
        if (lowerName.endsWith('.docx') || lowerName.endsWith('.xlsx')) {
          a.download = att.file_name || 'documento';
        } else {
          a.target = '_blank';
          a.rel = 'noopener noreferrer';
        }
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
      } catch (err: any) {
        alert(err?.response?.data?.detail || 'Não foi possível abrir o documento anexado.');
      }
    } else if (rawUrl) {
      window.open(resolveMediaUrl(rawUrl), '_blank', 'noopener,noreferrer');
    }
  };

  const handleUploadPendingDocs = async () => {
    if (!selectedItem) return;
    setUploadDocsError('');
    setUploadDocsSuccess('');

    const filled = pendingUploads.filter((r) => r.docLabel.trim() || r.file);
    if (filled.length === 0) {
      setUploadDocsError('Adicione ao menos um documento com nome e arquivo para enviar.');
      return;
    }

    for (let i = 0; i < filled.length; i++) {
      const row = filled[i];
      if (!row.docLabel.trim() || row.docLabel.trim().length < 2) {
        setUploadDocsError(`Informe o nome do documento na linha ${i + 1}.`);
        return;
      }
      if (!row.file) {
        setUploadDocsError(`Selecione o arquivo para "${row.docLabel.trim()}".`);
        return;
      }
      const lowerName = row.file.name.toLowerCase();
      if (!ALLOWED_ANALYST_EXTS.some((ext) => lowerName.endsWith(ext))) {
        setUploadDocsError(`Formato inválido em "${row.file.name}". Aceitos: PNG, JPG, DOCX, XLSX e PDF.`);
        return;
      }
    }

    setUploadingDocs(true);
    try {
      let latestAttachments = selectedItem.onboarding_link.attachments || [];
      for (const row of filled) {
        const fd = new FormData();
        fd.append('doc_label', row.docLabel.trim());
        fd.append('file', row.file!);
        const res = await api.post(
          `/sales-budgets/express/${selectedItem.budget_id}/onboarding-attachments`,
          fd,
          { headers: { 'Content-Type': 'multipart/form-data' } }
        );
        if (Array.isArray(res.data?.attachments)) {
          latestAttachments = res.data.attachments;
        }
      }

      setSelectedItem((prev) =>
        prev
          ? {
              ...prev,
              onboarding_link: { ...prev.onboarding_link, attachments: latestAttachments },
            }
          : prev
      );
      setPendingUploads([{ id: `doc-${Date.now()}`, docLabel: '', file: null }]);
      setUploadDocsSuccess(`${filled.length} documento(s) anexado(s) com sucesso!`);
      await fetchReviews(true);
    } catch (err: any) {
      setUploadDocsError(err?.response?.data?.detail || 'Erro ao enviar documento(s).');
    } finally {
      setUploadingDocs(false);
    }
  };

  const handleCopyPublicLink = (item: OnboardingReviewItem) => {
    const url = item.onboarding_link.public_url || `${window.location.origin}/ficha-cadastral/${item.onboarding_link.token}`;
    navigator.clipboard.writeText(url);
    setCopiedId(item.link_id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const handleConfirmApprove = async () => {
    if (!selectedItem) return;
    setApproving(true);
    setError('');
    try {
      const res = await api.post(`/sales-budgets/express/${selectedItem.budget_id}/approve-onboarding`, {
        observacao: approveNotes.trim() || undefined,
      });
      setIsApproveModalOpen(false);
      setApproveNotes('');
      setSuccessMsg(res.data?.message || 'Ficha Cadastral confirmada e aprovada com sucesso!');
      setTimeout(() => setSuccessMsg(''), 6000);
      await fetchReviews(false);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Erro ao aprovar a Ficha Cadastral.');
    } finally {
      setApproving(false);
    }
  };

  const handleConfirmReject = async () => {
    if (!selectedItem) return;
    if (rejectReason.trim().length < 3) {
      setRejectError('Informe o motivo detalhado da recusa (mínimo de 3 caracteres).');
      return;
    }
    setRejecting(true);
    setRejectError('');
    try {
      const res = await api.post(`/sales-budgets/express/${selectedItem.budget_id}/reject-onboarding`, {
        motivo: rejectReason.trim(),
        frontend_origin: window.location.origin,
      });
      setIsRejectModalOpen(false);
      setRejectReason('');
      setSuccessMsg(res.data?.message || 'Ficha recusada e vendedor notificado com sucesso.');
      setTimeout(() => setSuccessMsg(''), 6000);
      await fetchReviews(false);
    } catch (err: any) {
      setRejectError(err.response?.data?.detail || 'Erro ao registrar a recusa da Ficha Cadastral.');
    } finally {
      setRejecting(false);
    }
  };

  if (!isAnalista) {
    return (
      <div className="max-w-xl mx-auto mt-16 bg-bg-card border border-border-subtle rounded-2xl p-8 text-center space-y-3 shadow-sm">
        <div className="w-12 h-12 rounded-xl bg-rose-500/10 text-rose-600 flex items-center justify-center mx-auto">
          <AlertTriangle className="w-6 h-6" />
        </div>
        <h2 className="text-xl font-bold text-text-primary">Acesso Restrito — Analista de Cadastro</h2>
        <p className="text-sm text-text-muted">
          Esta tela é exclusiva para usuários habilitados com a flag <strong>Analista de Cadastro</strong> em{' '}
          <em>Segurança → Usuário</em>.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2.5">
            <ShieldCheck className="w-6 h-6 text-teal-600 dark:text-teal-400" />
            Análise Documental de Clientes
          </h1>
          <p className="text-sm text-text-muted mt-0.5">
            Acompanhe solicitações de Ficha Cadastral enviadas, acessos em tempo real pelos clientes, documentos anexados e aprove ou recuse cadastros.
          </p>
        </div>

        <Button
          type="button"
          variant="outline"
          onClick={() => fetchReviews(true)}
          disabled={loading || refreshing}
          className="flex items-center gap-2 text-xs font-semibold shrink-0"
        >
          <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
          Atualizar Fila &amp; Entregas
        </Button>
      </div>

      {error && (
        <div className="p-4 rounded-xl border border-rose-500/30 bg-rose-500/10 text-rose-700 dark:text-rose-300 text-sm flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {successMsg && (
        <div className="p-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 text-sm flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Stage Filter Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          {
            key: 'TODAS' as ReviewStage,
            label: 'Todas Solicitações',
            count: summary.total,
            accent: 'border-brand-primary/40 bg-brand-primary/5 text-brand-primary',
          },
          {
            key: 'AGUARDANDO_ANALISE' as ReviewStage,
            label: 'Preenchidas (Analisar)',
            count: summary.aguardando_analise,
            accent: 'border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300',
          },
          {
            key: 'ACESSADA_CLIENTE' as ReviewStage,
            label: 'Acessadas p/ Cliente',
            count: summary.acessadas,
            accent: 'border-sky-500/40 bg-sky-500/10 text-sky-700 dark:text-sky-300',
          },
          {
            key: 'ENVIADA' as ReviewStage,
            label: 'Enviadas (Não Abertas)',
            count: summary.enviadas,
            accent: 'border-slate-500/40 bg-slate-500/10 text-slate-700 dark:text-slate-300',
          },
          {
            key: 'APROVADA' as ReviewStage,
            label: 'Confirmadas',
            count: summary.aprovadas,
            accent: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
          },
          {
            key: 'RECUSADA' as ReviewStage,
            label: 'Recusadas',
            count: summary.recusadas,
            accent: 'border-rose-500/40 bg-rose-500/10 text-rose-700 dark:text-rose-300',
          },
        ].map((card) => {
          const isActive = activeStage === card.key;
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => setActiveStage(card.key)}
              className={`text-left p-3.5 rounded-xl border transition-all cursor-pointer ${
                isActive
                  ? `${card.accent} ring-2 ring-brand-primary/20 shadow-sm`
                  : 'bg-bg-card border-border-subtle hover:border-border-strong text-text-primary'
              }`}
            >
              <span className="text-[11px] font-bold uppercase tracking-wider opacity-80 block truncate">
                {card.label}
              </span>
              <span className="text-2xl font-extrabold font-mono mt-1 block">{card.count}</span>
            </button>
          );
        })}
      </div>

      {/* Search & Table Card */}
      <div className="bg-bg-card border border-border-subtle rounded-2xl shadow-sm overflow-hidden">
        <div className="p-4 border-b border-border-subtle flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 text-text-muted absolute left-3.5 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Buscar por cliente, CPF/CNPJ, proposta (ex: STL-390) ou vendedor..."
              className="w-full pl-10 pr-4 py-2 text-sm rounded-xl border border-border-subtle bg-bg-surface text-text-primary focus:border-brand-primary outline-none"
            />
          </div>
          <span className="text-xs text-text-muted font-medium">
            Exibindo <strong>{filteredItems.length}</strong> solicitação(ões)
          </span>
        </div>

        {loading ? (
          <div className="py-20 text-center space-y-2">
            <Loader2 className="w-8 h-8 animate-spin text-brand-primary mx-auto" />
            <p className="text-sm text-text-muted">Carregando fila de análise cadastral...</p>
          </div>
        ) : filteredItems.length === 0 ? (
          <div className="py-16 text-center text-text-muted space-y-2">
            <FileText className="w-10 h-10 mx-auto opacity-30" />
            <p className="text-sm font-semibold text-text-primary">Nenhuma solicitação encontrada neste filtro.</p>
            <p className="text-xs">Assim que um link de Ficha Cadastral for enviado ou preenchido, ele aparecerá aqui.</p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm border-collapse min-w-[920px]">
              <thead>
                <tr className="bg-bg-deep/30 border-b border-border-subtle text-[11px] font-bold uppercase tracking-wider text-text-muted">
                  <th className="py-3 px-4">Proposta / Vendedor</th>
                  <th className="py-3 px-4">Cliente</th>
                  <th className="py-3 px-4">Envio &amp; Acessos do Cliente</th>
                  <th className="py-3 px-4">Documentos</th>
                  <th className="py-3 px-4">Status Documental</th>
                  <th className="py-3 px-4 text-right">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/60">
                {filteredItems.map((item) => {
                  const lnk = item.onboarding_link;
                  const meta = STAGE_META[item.stage];
                  const StageIcon = meta.icon;
                  const waStatus = lnk.whatsapp_delivery?.delivery_status || lnk.whatsapp_delivery?.status;
                  const emStatus = lnk.email_delivery?.status;

                  return (
                    <tr
                      key={item.link_id}
                      className={`hover:bg-bg-subtle/50 transition-colors ${
                        item.stage === 'AGUARDANDO_ANALISE' ? 'bg-amber-500/[0.03]' : ''
                      }`}
                    >
                      <td className="py-3.5 px-4">
                        <div className="font-mono font-bold text-text-primary">{item.numero_orcamento}</div>
                        <div className="text-xs text-text-muted mt-0.5">{item.vendedor_nome}</div>
                        <div className="text-[11px] font-mono text-text-muted">{fmtCurrency(item.valor_total)}</div>
                      </td>

                      <td className="py-3.5 px-4 max-w-[240px]">
                        <div className="font-semibold text-text-primary truncate" title={item.cliente_nome}>
                          {item.cliente_nome}
                        </div>
                        <div className="text-xs font-mono text-text-muted mt-0.5">
                          {item.cliente_documento || 'CPF/CNPJ pendente'}
                        </div>
                      </td>

                      <td className="py-3.5 px-4 space-y-1 text-xs">
                        <div className="flex flex-wrap items-center gap-1.5">
                          {lnk.recipient_whatsapp && (
                            <span
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                                waStatus === 'READ'
                                  ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30'
                                  : waStatus === 'DELIVERED' || waStatus === 'SENT' || waStatus === 'SERVER_ACK'
                                  ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
                                  : 'bg-bg-deep text-text-muted border-border-subtle'
                              }`}
                              title={`WhatsApp: ${lnk.recipient_whatsapp}`}
                            >
                              <MessageCircle className="w-3 h-3" />
                              {waStatus === 'READ'
                                ? 'WA Lido'
                                : waStatus === 'DELIVERED'
                                ? 'WA Entregue'
                                : 'WA Enviado'}
                            </span>
                          )}

                          {lnk.recipient_email && (
                            <span
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold border ${
                                emStatus === 'SENT'
                                  ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30'
                                  : emStatus === 'FAILED' || emStatus === 'BOUNCED'
                                  ? 'bg-rose-500/15 text-rose-700 border-rose-500/30'
                                  : 'bg-bg-deep text-text-muted border-border-subtle'
                              }`}
                              title={`E-mail: ${lnk.recipient_email}`}
                            >
                              <Mail className="w-3 h-3" />
                              {emStatus === 'SENT' ? 'E-mail Aceito' : 'E-mail'}
                            </span>
                          )}
                        </div>

                        <div className="text-[11px] text-text-muted">
                          {lnk.open_count > 0 ? (
                            <span className="text-sky-700 dark:text-sky-300 font-semibold">
                              ✓ Aberto {lnk.open_count}x pelo cliente
                              {lnk.last_opened_at
                                ? ` (último: ${new Date(lnk.last_opened_at).toLocaleString('pt-BR')})`
                                : ''}
                            </span>
                          ) : (
                            <span>Ainda não aberto pelo cliente</span>
                          )}
                        </div>
                      </td>

                      <td className="py-3.5 px-4">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-bold border ${
                            (lnk.attachments?.length || 0) > 0
                              ? 'bg-teal-500/10 text-teal-700 dark:text-teal-300 border-teal-500/30'
                              : 'bg-bg-surface text-text-muted border-border-subtle'
                          }`}
                        >
                          <FileText className="w-3.5 h-3.5" />
                          {lnk.attachments?.length || 0} anexo(s)
                        </span>
                        {lnk.submitted_at && (
                          <div className="text-[11px] text-text-muted mt-1">
                            Enviada em {new Date(lnk.submitted_at).toLocaleString('pt-BR')}
                          </div>
                        )}
                      </td>

                      <td className="py-3.5 px-4">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-bold border ${meta.badgeClass}`}
                        >
                          <StageIcon className="w-3.5 h-3.5" />
                          {meta.label}
                        </span>
                        {lnk.approved_by_name && lnk.approved_at && (
                          <div className="text-[11px] text-emerald-700 dark:text-emerald-400 mt-1 font-medium">
                            Por {lnk.approved_by_name} ({new Date(lnk.approved_at).toLocaleDateString('pt-BR')})
                          </div>
                        )}
                        {lnk.rejected_by_name && lnk.rejected_at && (
                          <div
                            className="text-[11px] text-rose-600 dark:text-rose-400 mt-1 font-medium truncate max-w-[210px]"
                            title={lnk.rejection_reason || ''}
                          >
                            Por {lnk.rejected_by_name}: {lnk.rejection_reason}
                          </div>
                        )}
                      </td>

                      <td className="py-3.5 px-4 text-right">
                        <div className="inline-flex items-center gap-2">
                          <Button
                            type="button"
                            onClick={() => handleOpenDetail(item)}
                            className={`text-xs font-bold flex items-center gap-1.5 ${
                              item.stage === 'AGUARDANDO_ANALISE'
                                ? 'bg-teal-600 hover:bg-teal-700 text-white'
                                : 'bg-bg-surface hover:bg-bg-subtle text-text-primary border border-border-subtle'
                            }`}
                          >
                            <Eye className="w-3.5 h-3.5" />
                            {item.stage === 'AGUARDANDO_ANALISE' ? 'Analisar Ficha' : 'Ver Detalhes'}
                          </Button>

                          <button
                            type="button"
                            onClick={() => navigate(`/comercial/vendas-express/${item.budget_id}`)}
                            className="p-2 rounded-lg border border-border-subtle bg-bg-surface hover:bg-bg-subtle text-text-muted hover:text-text-primary transition-colors cursor-pointer"
                            title="Abrir Oportunidade na Venda Express"
                          >
                            <ArrowUpRight className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Modal Completo de Análise Documental */}
      {selectedItem && (
        <Modal
          isOpen={Boolean(selectedItem)}
          onClose={handleCloseDetail}
          title={`Análise Documental — Proposta ${selectedItem.numero_orcamento}`}
          maxWidth="5xl"
        >
          <div className="space-y-5">
            {/* Top Bar Summary */}
            <div className="p-4 rounded-xl bg-bg-surface border border-border-subtle flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Building2 className="w-4 h-4 text-brand-primary" />
                  <span className="font-bold text-base text-text-primary">{selectedItem.cliente_nome}</span>
                  {selectedItem.cliente_documento && (
                    <span className="text-xs font-mono px-2 py-0.5 rounded bg-bg-deep text-text-secondary">
                      {selectedItem.cliente_documento}
                    </span>
                  )}
                </div>
                <p className="text-xs text-text-muted">
                  Representante: <strong className="text-text-primary">{selectedItem.vendedor_nome}</strong> • Valor da Venda:{' '}
                  <strong className="text-text-primary font-mono">{fmtCurrency(selectedItem.valor_total)}</strong> • Acessos do Cliente:{' '}
                  <strong className="text-text-primary">{selectedItem.onboarding_link.open_count}x</strong>
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => handleCopyPublicLink(selectedItem)}
                  className="text-xs flex items-center gap-1.5"
                >
                  {copiedId === selectedItem.link_id ? (
                    <Check className="w-3.5 h-3.5 text-emerald-600" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                  {copiedId === selectedItem.link_id ? 'Link Copiado!' : 'Copiar Link do Cliente'}
                </Button>

                <Button
                  type="button"
                  variant="outline"
                  onClick={() => navigate(`/comercial/vendas-express/${selectedItem.budget_id}`)}
                  className="text-xs flex items-center gap-1.5"
                >
                  <ArrowUpRight className="w-3.5 h-3.5" />
                  Abrir Oportunidade
                </Button>
              </div>
            </div>

            {/* Banner de Parecer Anterior (se Aprovada ou Recusada) */}
            {selectedItem.onboarding_link.status === 'APROVADO' && (
              <div className="p-3.5 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-xs text-emerald-800 dark:text-emerald-300 flex items-start gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <p className="font-bold">
                    Cadastro confirmado por {selectedItem.onboarding_link.approved_by_name || 'Analista de Cadastro'}
                    {selectedItem.onboarding_link.approved_at
                      ? ` em ${new Date(selectedItem.onboarding_link.approved_at).toLocaleString('pt-BR')}`
                      : ''}
                  </p>
                  {selectedItem.onboarding_link.review_notes && (
                    <p className="mt-1 opacity-90">Observação: {selectedItem.onboarding_link.review_notes}</p>
                  )}
                </div>
              </div>
            )}

            {selectedItem.onboarding_link.status === 'REJEITADO' && (
              <div className="p-3.5 rounded-xl border border-rose-500/30 bg-rose-500/10 text-xs text-rose-800 dark:text-rose-300 flex items-start gap-2.5">
                <XCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                <div>
                  <p className="font-bold">
                    Ficha recusada por {selectedItem.onboarding_link.rejected_by_name || 'Analista de Cadastro'}
                    {selectedItem.onboarding_link.rejected_at
                      ? ` em ${new Date(selectedItem.onboarding_link.rejected_at).toLocaleString('pt-BR')}`
                      : ''}
                  </p>
                  <p className="mt-1">
                    <strong>Motivo registrado:</strong> {selectedItem.onboarding_link.rejection_reason}
                  </p>
                </div>
              </div>
            )}

            {/* Documentos Anexados em Destaque + Upload pelo Analista */}
            <div className="p-4 rounded-xl border border-border-subtle bg-bg-surface space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-bold uppercase tracking-wider text-text-muted flex items-center gap-1.5">
                  <FileText className="w-4 h-4 text-teal-600" />
                  Documentos Anexados ({selectedItem.onboarding_link.attachments?.length || 0})
                </h3>
                <span className="text-[11px] text-text-muted">
                  Aceitos: PNG, JPG, DOCX, XLSX, PDF (máx. 15 MB)
                </span>
              </div>

              {(selectedItem.onboarding_link.attachments || []).length === 0 ? (
                <p className="text-xs text-text-muted italic">Nenhum documento anexado até o momento.</p>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {selectedItem.onboarding_link.attachments.map((att) => {
                    const isAnalystDoc =
                      att.source === 'ANALYST' || String(att.doc_key || '').startsWith('analista_');
                    const uploaderLabel = isAnalystDoc
                      ? att.uploaded_by || 'Analista'
                      : att.uploaded_by && att.uploaded_by !== 'Ficha do Cliente'
                        ? att.uploaded_by
                        : selectedItem.cliente_nome || 'Cliente';

                    return (
                      <button
                        key={att.id}
                        type="button"
                        onClick={() => handleOpenAttachment(att)}
                        className="text-left p-3 rounded-xl border border-border-subtle bg-bg-card hover:border-teal-500/50 flex items-center gap-3 text-xs transition-colors"
                      >
                        <FileText
                          className={`w-4 h-4 shrink-0 ${
                            isAnalystDoc ? 'text-sky-600' : 'text-teal-600'
                          }`}
                        />
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <p className="font-bold text-text-primary truncate">{att.doc_label}</p>
                            <span
                              className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-semibold max-w-full truncate ${
                                isAnalystDoc
                                  ? 'bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/20'
                                  : 'bg-teal-500/10 text-teal-700 dark:text-teal-300 border border-teal-500/20'
                              }`}
                              title={
                                isAnalystDoc
                                  ? `Anexado na Análise por ${uploaderLabel}`
                                  : `Enviado pela Ficha do Cliente (${uploaderLabel})`
                              }
                            >
                              {isAnalystDoc ? `Análise • ${uploaderLabel}` : `Cliente • ${uploaderLabel}`}
                            </span>
                          </div>
                          <p className="text-text-muted truncate">{att.file_name}</p>
                        </div>
                        <ExternalLink className="w-4 h-4 text-text-muted shrink-0" />
                      </button>
                    );
                  })}
                </div>
              )}

              {/* Área de Upload de Novos Documentos pelo Analista */}
              <div className="pt-3 border-t border-border-subtle space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-bold text-text-primary flex items-center gap-1.5">
                    <UploadCloud className="w-4 h-4 text-brand-primary" />
                    Anexar Novo(s) Documento(s) na Análise
                  </span>
                  <button
                    type="button"
                    onClick={() =>
                      setPendingUploads((prev) => [
                        ...prev,
                        { id: `doc-${Date.now()}-${prev.length}`, docLabel: '', file: null },
                      ])
                    }
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold border border-border-subtle bg-bg-card hover:bg-bg-subtle text-brand-primary transition-colors"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    Adicionar outro documento
                  </button>
                </div>

                {uploadDocsError && (
                  <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-600 text-xs font-medium">
                    {uploadDocsError}
                  </div>
                )}
                {uploadDocsSuccess && (
                  <div className="p-2.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-700 text-xs font-medium">
                    {uploadDocsSuccess}
                  </div>
                )}

                <div className="space-y-2">
                  {pendingUploads.map((row, idx) => (
                    <div
                      key={row.id}
                      className="grid grid-cols-1 sm:grid-cols-12 gap-2 items-center p-2.5 rounded-lg border border-border-subtle bg-bg-card"
                    >
                      <div className="sm:col-span-5">
                        <input
                          type="text"
                          value={row.docLabel}
                          onChange={(e) =>
                            setPendingUploads((prev) =>
                              prev.map((r) => (r.id === row.id ? { ...r, docLabel: e.target.value } : r))
                            )
                          }
                          placeholder={`Nome do documento ${idx + 1} (ex.: Contrato Social)`}
                          className="w-full px-3 py-1.5 text-xs rounded-lg border border-border-subtle bg-bg-surface text-text-primary outline-none focus:border-brand-primary"
                        />
                      </div>
                      <div className="sm:col-span-6">
                        <input
                          type="file"
                          accept=".png,.jpg,.jpeg,.docx,.xlsx,.pdf"
                          onChange={(e) => {
                            const f = e.target.files?.[0] || null;
                            setPendingUploads((prev) =>
                              prev.map((r) => (r.id === row.id ? { ...r, file: f } : r))
                            );
                          }}
                          className="w-full text-xs text-text-muted file:mr-2 file:py-1 file:px-2.5 file:rounded-md file:border file:border-border-subtle file:text-xs file:font-semibold file:bg-bg-surface file:text-text-primary hover:file:bg-bg-subtle"
                        />
                      </div>
                      <div className="sm:col-span-1 flex justify-end">
                        {pendingUploads.length > 1 && (
                          <button
                            type="button"
                            onClick={() =>
                              setPendingUploads((prev) => prev.filter((r) => r.id !== row.id))
                            }
                            className="p-1.5 rounded-md text-rose-600 hover:bg-rose-500/10"
                            title="Remover linha"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>

                <div className="flex justify-end">
                  <Button
                    type="button"
                    disabled={uploadingDocs}
                    onClick={handleUploadPendingDocs}
                    className="text-xs font-bold flex items-center gap-1.5"
                  >
                    {uploadingDocs ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <UploadCloud className="w-4 h-4" />
                    )}
                    {uploadingDocs ? 'Enviando...' : 'Enviar Documento(s)'}
                  </Button>
                </div>
              </div>
            </div>

            {/* Dados Preenchidos na Ficha */}
            {selectedItem.onboarding_link.submitted_data ? (
              <FichaCadastralDataViewer
                data={selectedItem.onboarding_link.submitted_data}
                attachments={selectedItem.onboarding_link.attachments}
                submittedAt={selectedItem.onboarding_link.submitted_at}
                approvedAt={selectedItem.onboarding_link.approved_at}
              />
            ) : (
              <div className="p-8 rounded-xl border border-dashed border-border-subtle text-center space-y-2 text-text-muted">
                <Clock className="w-8 h-8 mx-auto opacity-40" />
                <p className="text-sm font-semibold text-text-primary">
                  O cliente ainda não enviou o formulário preenchido.
                </p>
                <p className="text-xs">
                  {selectedItem.onboarding_link.open_count > 0
                    ? `O link já foi acessado ${selectedItem.onboarding_link.open_count} vez(es) pelo cliente e está em preenchimento.`
                    : 'A solicitação foi enviada e aguarda o primeiro acesso do cliente.'}
                </p>
              </div>
            )}

            {/* Barra de Decisão do Analista */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-4 border-t border-border-subtle">
              <Button type="button" variant="outline" onClick={handleCloseDetail} className="text-xs">
                Fechar
              </Button>

              {selectedItem.budget_status !== 'ENVIADO_ERP' &&
                selectedItem.budget_status !== 'GANHO' &&
                selectedItem.onboarding_link.status !== 'APROVADO' &&
                Boolean(selectedItem.onboarding_link.submitted_data) && (
                <div className="flex flex-wrap items-center gap-2.5">
                  <Button
                    type="button"
                    onClick={() => {
                      setRejectReason(selectedItem.onboarding_link.rejection_reason || '');
                      setRejectError('');
                      setIsRejectModalOpen(true);
                    }}
                    className="bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold flex items-center gap-1.5"
                  >
                    <XCircle className="w-4 h-4" />
                    Recusar / Solicitar Correção
                  </Button>

                  <Button
                    type="button"
                    onClick={() => {
                      setApproveNotes('');
                      setIsApproveModalOpen(true);
                    }}
                    className="bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold flex items-center gap-1.5"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    Confirmar e Aprovar Cadastro
                  </Button>
                </div>
              )}
            </div>
          </div>
        </Modal>
      )}

      {/* Sub-modal: Confirmar Aprovação */}
      {isApproveModalOpen && selectedItem && (
        <Modal
          isOpen={isApproveModalOpen}
          onClose={() => setIsApproveModalOpen(false)}
          title="Confirmar Aprovação da Ficha Cadastral"
          maxWidth="md"
        >
          <div className="space-y-4 text-sm">
            <p className="text-text-secondary">
              Confirma que os dados cadastrais e documentos anexados do cliente{' '}
              <strong>{selectedItem.cliente_nome}</strong> (Proposta <strong>{selectedItem.numero_orcamento}</strong>) foram conferidos e estão válidos?
            </p>
            <div>
              <label className="block text-xs font-bold text-text-muted uppercase mb-1">
                Observação / Parecer da Análise (Opcional)
              </label>
              <textarea
                rows={3}
                value={approveNotes}
                onChange={(e) => setApproveNotes(e.target.value)}
                placeholder="Ex: Contrato social, documento do sócio e comprovante conferidos."
                className="w-full px-3 py-2 rounded-xl border border-border-subtle bg-bg-surface text-text-primary text-sm outline-none focus:border-brand-primary resize-none"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setIsApproveModalOpen(false)} disabled={approving}>
                Cancelar
              </Button>
              <Button
                type="button"
                onClick={handleConfirmApprove}
                disabled={approving}
                className="bg-emerald-600 hover:bg-emerald-700 text-white font-bold flex items-center gap-1.5"
              >
                {approving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle2 className="w-4 h-4" />}
                Confirmar Cadastro
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* Sub-modal: Recusar Ficha */}
      {isRejectModalOpen && selectedItem && (
        <Modal
          isOpen={isRejectModalOpen}
          onClose={() => setIsRejectModalOpen(false)}
          title="Recusar Ficha Cadastral / Solicitar Correção"
          maxWidth="md"
        >
          <div className="space-y-4 text-sm">
            <p className="text-text-secondary">
              Informe abaixo a pendência encontrada. O vendedor responsável (<strong>{selectedItem.vendedor_nome}</strong>) receberá um aviso automático por e-mail e notificação interna, e o link do cliente permanecerá aberto para correção.
            </p>
            {rejectError && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-700 dark:text-rose-300">
                {rejectError}
              </div>
            )}
            <div>
              <label className="block text-xs font-bold text-rose-600 uppercase mb-1">
                Motivo da Recusa / Pendência Documental *
              </label>
              <textarea
                rows={4}
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="Ex: Falta anexar documento com foto legível do representante legal e última alteração contratual."
                className="w-full px-3 py-2 rounded-xl border border-border-subtle bg-bg-surface text-text-primary text-sm outline-none focus:border-rose-500 resize-none"
              />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => setIsRejectModalOpen(false)} disabled={rejecting}>
                Cancelar
              </Button>
              <Button
                type="button"
                onClick={handleConfirmReject}
                disabled={rejecting}
                className="bg-rose-600 hover:bg-rose-700 text-white font-bold flex items-center gap-1.5"
              >
                {rejecting ? <Loader2 className="w-4 h-4 animate-spin" /> : <XCircle className="w-4 h-4" />}
                Registrar Recusa e Avisar Vendedor
              </Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
};

export default CustomerOnboardingAnalysisList;
