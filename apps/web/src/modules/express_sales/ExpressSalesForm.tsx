import { useState, useEffect, useRef, useMemo } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { 
  Zap, Plus, Trash2, Save, ArrowLeft, History, AlertTriangle, 
  CheckCircle2, Building2, CreditCard, Package,
  RefreshCw, Clock, ShoppingCart, Repeat, X, Eye,
  Printer, Layers, Loader2, Search, ShieldAlert, ShieldCheck,
  KeyRound, XCircle, Lock, Check,
  Send, Copy, ExternalLink, FileText, MessageCircle, Mail, UploadCloud, TrendingUp
} from 'lucide-react';
import { api, resolveMediaUrl } from '../../services/api';
import { warsLabApi } from '../../services/warsLabApi';
import { useAuth } from '../../contexts/AuthContext';
import { Button } from '../../components/ui/Button';
import { Input } from '../../components/ui/Input';
import { Tooltip } from '../../components/ui/Tooltip';
import { OpportunityKitSearchModal } from '../../components/modals/OpportunityKitSearchModal';
import { OpportunityKitForm } from '../opportunity_kits/OpportunityKitForm';
import { QuickCustomerCreateModal } from '../../components/modals/QuickCustomerCreateModal';
import { ProposalGroupingModal, type ProposalKitInfo, type ProposalKitGroup } from '../sales_budgets/components/ProposalGroupingModal';
import { FichaCadastralDataViewer } from './components/FichaCadastralDataViewer';
import { ExpressDrvPanel, type ExpressDreData } from './components/ExpressDrvPanel';
import { ExpressProposalModal } from './components/ExpressProposalModal';
import Modal from '../../components/modals/Modal';

interface SalesTeamItem {
  id: string;
  nome: string;
  nomenclatura_orcamento?: string | null;
  numero_proposta?: number;
  ativo?: boolean;
  permite_venda_express?: boolean;
  members?: { user_id: string; cargo: string }[];
}

interface PaymentMethodItem {
  id: string;
  nome: string;
  is_active: boolean;
}

interface CustomerOption {
  id: string;
  razao_social: string;
  nome_fantasia?: string;
  cnpj?: string;
}

interface ExpressItemRow {
  opportunity_kit_id: string;
  nome_kit: string;
  tipo_contrato: string;
  tipo_precificacao: string;
  quantidade: number;
  custo_unitario: number;
  valor_unitario_base: number;
  desconto_percentual: number;
  acrescimo_percentual: number;
  valor_unitario_final: number;
  valor_total_final: number;
  fator_efetivo: number;
  comissao_percentual: number;
  valor_comissao_estimada: number;
  valor_comissao_bruta?: number;
  comissao_bruta_percentual?: number;
  valor_dsr?: number;
  valor_fgts?: number;
  valor_inss?: number;
  valor_demais?: number;
  comissao_liquida_percentual?: number;
  valor_comissao_liquida?: number;
  despesa_operacional_percentual?: number;
  valor_despesa_operacional?: number;
  valor_despesas_venda?: number;
  despesas_venda_percentual?: number;
  lucro_unitario_estimado: number;
  margem_estimada: number;
  commercial_policy_id?: string | null;
  nome_politica?: string | null;
  fator_limite_politica?: number | null;
  requer_aprovacao: boolean;
  motivo_aprovacao?: string | null;
  valor_instalacao?: number;
  instalacao_inclusa?: boolean;
  valor_produtos?: number;
  valor_servicos_instalacao?: number;
  origem_preco?: 'VALOR_FINAL' | 'DESCONTO' | 'ACRESCIMO' | 'TABELA';
  isCalculating?: boolean;
}

interface OnboardingAttachment {
  id: string;
  doc_key: string;
  doc_label: string;
  file_name: string;
  file_url: string;
  file_size?: number;
  uploaded_at?: string;
}

interface WhatsAppDeliveryDetail {
  log_id: string;
  status: string;
  delivery_status?: string;
  recipient_phone?: string;
  error_message?: string | null;
  sent_at?: string | null;
  delivered_at?: string | null;
  read_at?: string | null;
}

interface EmailDeliveryDetail {
  log_id: string;
  status: string;
  recipient_email?: string;
  sender_email?: string | null;
  error_message?: string | null;
  sent_at?: string | null;
  first_opened_at?: string | null;
  last_opened_at?: string | null;
  open_count?: number;
}

interface ProposalDeliveryInfo {
  has_dispatches: boolean;
  total_dispatches: number;
  whatsapp_count?: number;
  email_count?: number;
  last_sent_at?: string | null;
  last_sent_by?: string | null;
  is_read_by_client: boolean;
  wa_is_read?: boolean;
  email_is_read?: boolean;
  email_open_count?: number;
  first_read_at?: string | null;
  whatsapp_delivery?: WhatsAppDeliveryDetail | null;
  email_delivery?: EmailDeliveryDetail | null;
}

interface OnboardingLinkInfo {
  id: string;
  token: string;
  public_url: string;
  status: string;
  recipient_whatsapp?: string | null;
  recipient_email?: string | null;
  whatsapp_sent_at?: string | null;
  email_sent_at?: string | null;
  whatsapp_delivery?: WhatsAppDeliveryDetail | null;
  email_delivery?: EmailDeliveryDetail | null;
  first_opened_at?: string | null;
  last_opened_at?: string | null;
  open_count?: number;
  submitted_data?: Record<string, any> | null;
  attachments: OnboardingAttachment[];
  submitted_at?: string | null;
  approved_at?: string | null;
  approved_by_name?: string | null;
  rejected_at?: string | null;
  rejected_by_name?: string | null;
  rejection_reason?: string | null;
  review_notes?: string | null;
  inside_orcamento_id?: number | null;
  inside_cliente_id?: number | null;
  inside_prospect_id?: number | null;
  inside_synced_at?: string | null;
  inside_last_error?: string | null;
}

const ONBOARDING_STATUS_LABELS: Record<string, string> = {
  AGUARDANDO_CLIENTE: 'Aguardando preenchimento do cliente',
  PREENCHIDO_AGUARDANDO_APROVACAO: 'Preenchida — em análise documental',
  APROVADO: 'Ficha cadastral aprovada',
  REJEITADO: 'Recusada na análise documental — aguardando correção',
};

const WORKFLOW_STEPS: { key: string; label: string; statuses: string[] }[] = [
  { key: 'EDICAO', label: 'Em Edição', statuses: ['EM_LANCAMENTO', 'RETORNADO_VENDEDOR'] },
  { key: 'APROV_INTERNA', label: 'Aprovação Interna', statuses: ['EM_APROVACAO_INTERNA', 'APROVADO'] },
  { key: 'APROV_CLIENTE', label: 'Aprovação do Cliente', statuses: ['EM_APROVACAO_CLIENTE'] },
  { key: 'CADASTRO', label: 'Cadastro / Atualização', statuses: ['EM_CADASTRO_CLIENTE'] },
  { key: 'APROVADO', label: 'Aprovado', statuses: ['GANHO'] },
  { key: 'ERP', label: 'Enviado ao ERP', statuses: ['ENVIADO_ERP'] },
];

interface AuditDiffRecord {
  id: string;
  versao: number;
  status_anterior: string;
  status_novo: string;
  usuario_nome: string;
  descricao: string;
  diff_changes?: any;
  data_movimentacao: string;
}

interface NumericValueInputProps {
  value: number | undefined | null;
  onChange: (val: number) => void;
  decimals?: number;
  min?: number;
  max?: number;
  placeholder?: string;
  className?: string;
  disabled?: boolean;
}

const NumericValueInput: React.FC<NumericValueInputProps> = ({
  value,
  onChange,
  decimals = 2,
  min,
  max,
  placeholder = '0.00',
  className = '',
  disabled = false
}) => {
  const [localStr, setLocalStr] = useState<string>(() => {
    const num = Number(value || 0);
    return isNaN(num) ? '' : num.toFixed(decimals);
  });
  const [isFocused, setIsFocused] = useState(false);
  const isDirtyRef = useRef(false);
  const lastEmittedRef = useRef<number | null>(null);

  useEffect(() => {
    if (!isFocused) {
      const num = Number(value);
      setLocalStr(isNaN(num) || value === undefined || value === null ? '' : num.toFixed(decimals));
    }
  }, [value, isFocused, decimals]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (disabled) return;
    const raw = e.target.value;
    isDirtyRef.current = true;

    if (raw === '') {
      setLocalStr('');
      lastEmittedRef.current = 0;
      onChange(0);
      return;
    }

    const normalized = raw.replace(',', '.');
    if (/^\d*\.?\d*$/.test(normalized)) {
      setLocalStr(raw);
      const parsed = parseFloat(normalized);
      if (!isNaN(parsed)) {
        let finalVal = parsed;
        if (min !== undefined && finalVal < min) finalVal = min;
        if (max !== undefined && finalVal > max) finalVal = max;
        lastEmittedRef.current = finalVal;
        onChange(finalVal);
      }
    }
  };

  const handleBlur = () => {
    setIsFocused(false);
    if (!isDirtyRef.current) {
      // Field was not touched during this focus session (e.g. user just pressed Tab)
      const num = Number(value);
      setLocalStr(isNaN(num) || value === undefined || value === null ? '' : num.toFixed(decimals));
      return;
    }

    isDirtyRef.current = false;
    const normalized = localStr.replace(',', '.');
    let parsed = parseFloat(normalized);
    if (isNaN(parsed) || localStr.trim() === '') {
      parsed = 0;
    }
    if (min !== undefined && parsed < min) parsed = min;
    if (max !== undefined && parsed > max) parsed = max;
    setLocalStr(parsed.toFixed(decimals));
    if (lastEmittedRef.current !== parsed) {
      lastEmittedRef.current = parsed;
      onChange(parsed);
    }
  };

  const handleFocus = (e: React.FocusEvent<HTMLInputElement>) => {
    if (disabled) return;
    setIsFocused(true);
    isDirtyRef.current = false;
    lastEmittedRef.current = Number(value || 0);
    e.target.select();
  };

  return (
    <Input
      type="text"
      inputMode="decimal"
      value={localStr}
      placeholder={placeholder}
      onChange={handleChange}
      onFocus={handleFocus}
      onBlur={handleBlur}
      disabled={disabled}
      className={className}
    />
  );
};

export function ExpressSalesForm() {
  const navigate = useNavigate();
  const { id: budgetIdParam } = useParams<{ id: string }>();
  const { user, activeCompanyId } = useAuth();

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [refreshingStockAndCosts, setRefreshingStockAndCosts] = useState(false);
  const [error, setError] = useState('');
  const [successMsg, setSuccessMsg] = useState('');
  const [accessDenied, setAccessDenied] = useState(false);

  // Status & Approval State
  const [budgetStatus, setBudgetStatus] = useState<string>('EM_LANCAMENTO');
  const [isApproved, setIsApproved] = useState<boolean>(false);
  const [approverName, setApproverName] = useState<string>('');

  // Manager Authorization Modal State
  const [isAuthModalOpen, setIsAuthModalOpen] = useState(false);
  const [managerEmail, setManagerEmail] = useState('');
  const [managerPassword, setManagerPassword] = useState('');
  const [authError, setAuthError] = useState('');
  const [authLoading, setAuthLoading] = useState(false);
  const [showConfirmApprovalModal, setShowConfirmApprovalModal] = useState(false);

  // Finalize Sale Modal State
  const [isFinalizeModalOpen, setIsFinalizeModalOpen] = useState(false);
  const [finalizeStatus, setFinalizeStatus] = useState<'GANHO' | 'PERDIDO'>('GANHO');
  const [motivoPerda, setMotivoPerda] = useState('');
  const [finalizing, setFinalizing] = useState(false);
  const [recipientWhatsapp, setRecipientWhatsapp] = useState('');
  const [recipientEmail, setRecipientEmail] = useState('');

  // Customer Onboarding (Ficha Cadastral), Proposal Delivery & ERP State
  const [onboardingLink, setOnboardingLink] = useState<OnboardingLinkInfo | null>(null);
  const [proposalDelivery, setProposalDelivery] = useState<ProposalDeliveryInfo | null>(null);
  const [warsLabInfo, setWarsLabInfo] = useState<any>(null);
  const [sendingWarsLabReturn, setSendingWarsLabReturn] = useState(false);
  const [customerContact, setCustomerContact] = useState<{ email?: string; telefone?: string }>({});
  const [isResendModalOpen, setIsResendModalOpen] = useState(false);
  const [resendingOnboarding, setResendingOnboarding] = useState(false);
  const [refreshingDelivery, setRefreshingDelivery] = useState(false);
  const [resendModalError, setResendModalError] = useState('');
  const [finalizeModalError, setFinalizeModalError] = useState('');
  const [sendingErp, setSendingErp] = useState(false);
  const [erpSendError, setErpSendError] = useState('');
  const [erpPrecheck, setErpPrecheck] = useState<{
    ready: boolean;
    destino?: string;
    customer?: { nome?: string | null; documento?: string | null };
    produtos?: { codigo: number; descricao: string; quantidade: number; valor_total: number }[];
    servicos?: { codigo: number; descricao: string; quantidade: number; valor_total: number }[];
    recorrencias?: { codigo: number; descricao: string; quantidade: number; valor_total: number }[];
    dias_vencimento_opcoes?: number[];
    issues: { code: string; title: string; message: string; fix_type: string }[];
    totals?: { produtos: number; servicos: number; recorrencias?: number; valor_venda_unica: number; valor_mensal_recorrencia: number };
    vendedor?: { id?: string | null; name?: string | null; codigo_service?: number | null };
    forma_pagamento?: { id?: string | null; descricao?: string | null; codigo_service?: number | null };
    inside_formas_pagamento?: { codigo: number; descricao: string }[];
  } | null>(null);
  const [precheckLoading, setPrecheckLoading] = useState(false);
  const [precheckSaving, setPrecheckSaving] = useState(false);
  const [resettingPartialErp, setResettingPartialErp] = useState(false);
  const [retryingPartialItems, setRetryingPartialItems] = useState(false);
  const [isErpConfirmModalOpen, setIsErpConfirmModalOpen] = useState(false);
  const [selectedDiaVencimento, setSelectedDiaVencimento] = useState<number | null>(10);
  const [showEditCodesInPrecheck, setShowEditCodesInPrecheck] = useState(false);
  const [fixVendedorCode, setFixVendedorCode] = useState('');
  const [fixFormaPagamentoCode, setFixFormaPagamentoCode] = useState('');
  const [insideSyncInfo, setInsideSyncInfo] = useState<{
    insideOrcamentoId?: number | null;
    insideClienteId?: number | null;
    insideProspectId?: number | null;
    insideSyncedAt?: string | null;
    insideLastError?: string | null;
  }>({});
  const [isFichaDataModalOpen, setIsFichaDataModalOpen] = useState(false);

  // Header State
  const [customerId, setCustomerId] = useState('');
  const [customerCnpj, setCustomerCnpj] = useState('');
  const [customerSearch, setCustomerSearch] = useState('');
  const [pendingWinAfterCustomerCreate, setPendingWinAfterCustomerCreate] = useState(false);
  const [customersList, setCustomersList] = useState<CustomerOption[]>([]);
  const [salesTeamId, setSalesTeamId] = useState<string>('');
  const [salesTeams, setSalesTeams] = useState<SalesTeamItem[]>([]);
  const [vendedorId, setVendedorId] = useState<string>('');
  const [allUsers, setAllUsers] = useState<{ id: string; name: string }[]>([]);
  const [formaPagamentoId, setFormaPagamentoId] = useState<string>('');
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethodItem[]>([]);
  const [titulo, setTitulo] = useState('Venda Express / Varejo');
  const [observacoes, setObservacoes] = useState('');
  const [numeroOrcamento, setNumeroOrcamento] = useState<string>('');
  const [budgetVersion, setBudgetVersion] = useState<number>(1);

  // Items State & Tabs
  const [activeViewTab, setActiveViewTab] = useState<'VENDA_FORM' | 'DRV'>('VENDA_FORM');
  const [dreData, setDreData] = useState<ExpressDreData | null>(null);
  const [loadingDre, setLoadingDre] = useState<boolean>(false);
  const [downloadingDrePdf, setDownloadingDrePdf] = useState<boolean>(false);
  const [hasUnsavedDrvChanges, setHasUnsavedDrvChanges] = useState<boolean>(false);
  const [activeKitTab, setActiveKitTab] = useState<'VENDA' | 'RECORRENCIA'>('VENDA');
  const [items, setItems] = useState<ExpressItemRow[]>([]);

  // Modals & Drawers
  const [kitModalConfig, setKitModalConfig] = useState<{
    isOpen: boolean;
    title: string;
    allowedTypes: string[];
  }>({
    isOpen: false,
    title: 'Selecionar Kit de Venda',
    allowedTypes: ['VENDA_EQUIPAMENTOS', 'VENDA']
  });
  const [kitToEdit, setKitToEdit] = useState<{ id: string; nome: string } | null>(null);
  const [isCustomerModalOpen, setIsCustomerModalOpen] = useState(false);
  const [isHistoryDrawerOpen, setIsHistoryDrawerOpen] = useState(false);
  const [historyRecords, setHistoryRecords] = useState<AuditDiffRecord[]>([]);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [showCreateKitModal, setShowCreateKitModal] = useState(false);
  const [createKitTipoContrato, setCreateKitTipoContrato] = useState<string>('VENDA_EQUIPAMENTOS');
  const [isGroupingModalOpen, setIsGroupingModalOpen] = useState(false);
  const [proposalCustomGroupings, setProposalCustomGroupings] = useState<ProposalKitGroup[]>([]);
  const [generatingProposal, setGeneratingProposal] = useState(false);
  const [isProposalModalOpen, setIsProposalModalOpen] = useState(false);
  const [noDocumentRuleModalOpen, setNoDocumentRuleModalOpen] = useState(false);
  const [stockValidation, setStockValidation] = useState<any>(null);

  const debounceTimers = useRef<{ [key: string]: any }>({});

  useEffect(() => {
    if (!activeCompanyId) return;
    loadAuxiliaryData();
    if (budgetIdParam) {
      loadBudgetForEdit(budgetIdParam);
    }
  }, [activeCompanyId, budgetIdParam]);

  const loadAuxiliaryData = async () => {
    try {
      const [teamsRes, payRes, usersRes] = await Promise.allSettled([
        api.get(`/companies/${activeCompanyId}/sales-teams`),
        api.get(`/cadastro/formas-pagamento`),
        api.get(`/users`)
      ]);

      if (teamsRes.status === 'fulfilled') {
        const allTeams: any[] = teamsRes.value.data || [];
        // Filter teams that are active and have flag permite_venda_express === true
        const expressTeams: SalesTeamItem[] = allTeams.filter((t: any) => t.ativo && t.permite_venda_express);
        setSalesTeams(expressTeams);
        
        // Find team where current user is a member
        const userTeam = expressTeams.find((t: any) => 
          t.members && t.members.some((m: any) => String(m.user_id) === String(user?.id))
        );

        const isAdmin = user?.roles?.some((r: any) => {
          const roleName = typeof r === 'string' ? r : r.role || r.name;
          return roleName === 'ADMIN' || roleName === 'DIRETORIA';
        }) || Boolean((user as any)?.is_superuser);

        if (userTeam) {
          setSalesTeamId(userTeam.id);
        } else if (isAdmin && expressTeams.length > 0) {
          setSalesTeamId(expressTeams[0].id);
        } else {
          if (!budgetIdParam) {
            setAccessDenied(true);
          }
        }
      }

      if (payRes.status === 'fulfilled') {
        const activePayMethods = (payRes.value.data || [])
          .filter((p: any) => p.ativo !== false && (p.tipo_uso === 'VENDA' || p.tipo_uso === 'AMBOS' || !p.tipo_uso))
          .map((p: any) => ({
            id: p.id,
            nome: p.descricao || p.nome || 'Forma de Pagamento',
            is_active: p.ativo !== undefined ? p.ativo : true
          }));
        setPaymentMethods(activePayMethods);
        if (activePayMethods.length > 0 && !formaPagamentoId) {
          setFormaPagamentoId(activePayMethods[0].id);
        }
      }

      if (usersRes.status === 'fulfilled') {
        const usersList = usersRes.value.data || [];
        setAllUsers(usersList);
        if (user && !vendedorId) {
          setVendedorId(user.id);
        }
      }
    } catch (err) {
      console.error('Erro ao carregar dados auxiliares:', err);
    }
  };

  const searchCustomers = async (query: string) => {
    setCustomerSearch(query);
    if (customerId) {
      setCustomerId('');
      setCustomerCnpj('');
    }
    if (!query || query.trim().length < 2) {
      setCustomersList([]);
      return;
    }
    try {
      const res = await api.get(`/cadastro/clientes`, { params: { q: query.trim(), limit: 10 } });
      const rawList = Array.isArray(res.data) ? res.data : (res.data?.items || []);
      setCustomersList(rawList.map((c: any) => ({
        id: c.id,
        razao_social: c.razao_social,
        nome_fantasia: c.nome_fantasia,
        cnpj: c.cnpj
      })));
    } catch (err) {
      console.error('Erro ao buscar clientes:', err);
    }
  };

  const loadBudgetForEdit = async (bId: string) => {
    setLoading(true);
    setError('');
    try {
      const res = await api.get(`/sales-budgets/${bId}`);
      const b = res.data;
      setCustomerId(b.customer_id || '');
      setCustomerCnpj(b.customer?.cnpj_cpf || b.customer?.cnpj || '');
      setCustomerSearch(b.customer?.razao_social || b.customer?.nome_fantasia || b.customer_nome || b.cliente_nome_avulso || '');
      setSalesTeamId(b.sales_team_id || '');
      setVendedorId(b.vendedor_user_id || b.vendedor_id || user?.id || '');
      setFormaPagamentoId(b.forma_pagamento_id || '');
      setTitulo(b.titulo || 'Venda Express');
      setObservacoes(b.observacoes || '');
      setNumeroOrcamento(b.numero_orcamento || '');
      setBudgetVersion(b.versao || 1);
      setBudgetStatus(b.status || 'EM_LANCAMENTO');
      setOnboardingLink(b.onboarding_link || null);
      setProposalDelivery(b.proposal_delivery || null);
      setWarsLabInfo(b.wars_lab_info || null);
      setStockValidation(b.stock_validation || null);
      setInsideSyncInfo({
        insideOrcamentoId: b.inside_orcamento_id ?? b.onboarding_link?.inside_orcamento_id ?? null,
        insideClienteId: b.inside_cliente_id ?? b.onboarding_link?.inside_cliente_id ?? null,
        insideProspectId: b.inside_prospect_id ?? b.onboarding_link?.inside_prospect_id ?? null,
        insideSyncedAt: b.inside_synced_at ?? b.onboarding_link?.inside_synced_at ?? null,
        insideLastError: b.inside_last_error ?? b.onboarding_link?.inside_last_error ?? null,
      });
      setCustomerContact({ email: b.customer?.email || '', telefone: b.customer?.telefone || '' });
      const isStatusApproved = Boolean(b.approvals && b.approvals.length > 0) &&
        ['APROVADO', 'EM_APROVACAO_CLIENTE', 'EM_CADASTRO_CLIENTE', 'GANHO', 'ENVIADO_ERP'].includes(b.status);
      setIsApproved(Boolean(isStatusApproved));
      if (isStatusApproved && b.approvals && b.approvals.length > 0) {
        const lastAp = b.approvals[b.approvals.length - 1];
        setApproverName(lastAp?.usuario_aprovador_nome || lastAp?.usuario_aprovador?.name || '');
      } else {
        setApproverName('');
      }
      setProposalCustomGroupings(
        (b.proposal_custom_groupings || []).filter((g: any) => typeof g === 'object' && !g.is_express && g.nome_grupo)
      );

      // Load items (including any active kits linked directly to this sales_budget_id)
      const loadedItems: ExpressItemRow[] = [];
      const rawItems = [
        ...(b.items || []).map((i: any) => ({ ...i, isRental: false })),
        ...(b.rental_items || []).map((i: any) => ({ ...i, isRental: true })),
        ...(b.unlinked_express_kits || []).map((k: any) => ({
          opportunity_kit_id: k.opportunity_kit_id,
          quantidade: k.quantidade || 1,
          isRental: false,
          isUnlinkedKit: true,
        })),
      ];

      for (const item of rawItems) {
        if (!item.opportunity_kit_id) continue;
        try {
          const pricingRes = await api.post(`/sales-budgets/express/calculate-pricing`, {
            opportunity_kit_id: item.opportunity_kit_id,
            sales_budget_id: bId,
            sales_team_id: b.sales_team_id || null,
            quantidade: Number(item.quantidade) || 1,
            valor_final: Number(item.isRental ? item.valor_mensal : item.venda_unit) || undefined
          });
          const p = pricingRes.data;
          loadedItems.push({
            opportunity_kit_id: p.opportunity_kit_id,
            nome_kit: p.nome_kit || item.product_nome || item.descricao_servico || 'Kit',
            tipo_contrato: p.tipo_contrato,
            tipo_precificacao: p.tipo_precificacao,
            quantidade: Number(p.quantidade) || 1,
            custo_unitario: Number(p.custo_unitario) || 0,
            valor_unitario_base: Number(p.valor_unitario_base) || 0,
            desconto_percentual: Number(p.desconto_percentual) || 0,
            acrescimo_percentual: Number(p.acrescimo_percentual) || 0,
            valor_unitario_final: Number(p.valor_unitario_final) || 0,
            valor_total_final: Number(p.valor_total_final) || 0,
            fator_efetivo: Number(p.fator_efetivo) || 1,
            comissao_percentual: Number(p.comissao_percentual) || 0,
            valor_comissao_estimada: Number(p.valor_comissao_estimada) || 0,
            valor_comissao_bruta: Number(p.valor_comissao_bruta) || Number(p.valor_comissao_estimada) || 0,
            comissao_bruta_percentual: Number(p.comissao_bruta_percentual) || Number(p.comissao_percentual) || 0,
            valor_dsr: Number(p.valor_dsr) || 0,
            valor_fgts: Number(p.valor_fgts) || 0,
            valor_inss: Number(p.valor_inss) || 0,
            valor_demais: Number(p.valor_demais) || 0,
            comissao_liquida_percentual: Number(p.comissao_liquida_percentual) || 0,
            valor_comissao_liquida: Number(p.valor_comissao_liquida) || 0,
            despesa_operacional_percentual: Number(p.despesa_operacional_percentual) || 0,
            valor_despesa_operacional: Number(p.valor_despesa_operacional) || 0,
            valor_despesas_venda: Number(p.valor_despesas_venda) || 0,
            despesas_venda_percentual: Number(p.despesas_venda_percentual) || 0,
            lucro_unitario_estimado: Number(p.lucro_unitario_estimado) || 0,
            margem_estimada: Number(p.margem_estimada) || 0,
            commercial_policy_id: p.commercial_policy_id,
            nome_politica: p.nome_politica,
            fator_limite_politica: p.fator_limite_politica ? Number(p.fator_limite_politica) : null,
        valor_instalacao: Number(p.valor_instalacao) || 0,
        instalacao_inclusa: Boolean(p.instalacao_inclusa),
        valor_produtos: Number(p.valor_produtos) || 0,
        valor_servicos_instalacao: Number(p.valor_servicos_instalacao) || 0,
            requer_aprovacao: Boolean(p.requer_aprovacao),
            motivo_aprovacao: p.motivo_aprovacao,
            origem_preco: 'VALOR_FINAL'
          });
        } catch {
          const vFinal = Number(item.isRental ? item.valor_mensal : item.venda_unit) || 0;
          const qtd = Number(item.quantidade) || 1;
          const vTot = vFinal * qtd;
          const vCom = Number(item.isRental ? item.comissao_mensal : item.comissao_unit) * qtd;
          const vDespOp = Number(item.isRental ? item.despesa_operacional_mensal : item.despesa_operacional_unit) * qtd;
          const pCom = Number(item.perc_comissao) || 0;
          const pDespOp = vTot > 0 ? (vDespOp / vTot) * 100 : 0;
          loadedItems.push({
            opportunity_kit_id: item.opportunity_kit_id,
            nome_kit: item.product_nome || item.descricao_servico || 'Kit',
            tipo_contrato: item.isRental ? (item.tipo_contrato_kit || 'LOCACAO') : 'VENDA_EQUIPAMENTOS',
            tipo_precificacao: 'DINAMICO_CUSTO',
            quantidade: qtd,
            custo_unitario: Number(item.isRental ? item.custo_aquisicao_unit : item.custo_unit_base) || 0,
            valor_unitario_base: vFinal,
            desconto_percentual: 0,
            acrescimo_percentual: 0,
            valor_unitario_final: vFinal,
            valor_total_final: vTot,
            fator_efetivo: Number(item.isRental ? item.fator_margem : item.markup) || 1.0,
            comissao_percentual: pCom,
            valor_comissao_estimada: vCom,
            valor_comissao_bruta: vCom,
            comissao_bruta_percentual: pCom,
            valor_dsr: Number(item.isRental ? item.dsr_mensal : item.dsr_unit) * qtd || 0,
            valor_fgts: Number(item.isRental ? item.fgts_mensal : item.fgts_unit) * qtd || 0,
            valor_inss: Number(item.isRental ? item.inss_mensal : item.inss_unit) * qtd || 0,
            valor_demais: Number(item.isRental ? item.demais_incidencias_mensal : item.demais_incidencias_unit) * qtd || 0,
            comissao_liquida_percentual: pCom,
            valor_comissao_liquida: vCom,
            despesa_operacional_percentual: pDespOp,
            valor_despesa_operacional: vDespOp,
            valor_despesas_venda: vCom + vDespOp,
            despesas_venda_percentual: pCom + pDespOp,
            lucro_unitario_estimado: Number(item.isRental ? item.lucro_mensal : item.lucro_unit) || 0,
            margem_estimada: Number(item.isRental ? item.margem : item.margem_unit) || 0,
            requer_aprovacao: false
          });
        }
      }
      setItems(loadedItems);
    } catch (err: any) {
      console.error('Erro ao carregar orçamento:', err);
      setError('Erro ao carregar os dados da oportunidade.');
    } finally {
      setLoading(false);
    }
  };

  const handleAddKitFromModal = async (kit: any) => {
    if (!kit || !kit.id) return;
    try {
      const pricingRes = await api.post(`/sales-budgets/express/calculate-pricing`, {
        opportunity_kit_id: kit.id,
        sales_budget_id: budgetIdParam || null,
        sales_team_id: salesTeamId || null,
        quantidade: 1
      });
      const p = pricingRes.data;

      const newRow: ExpressItemRow = {
        opportunity_kit_id: p.opportunity_kit_id,
        nome_kit: p.nome_kit,
        tipo_contrato: p.tipo_contrato,
        tipo_precificacao: p.tipo_precificacao,
        quantidade: Number(p.quantidade) || 1,
        custo_unitario: Number(p.custo_unitario) || 0,
        valor_unitario_base: Number(p.valor_unitario_base) || 0,
        desconto_percentual: Number(p.desconto_percentual) || 0,
        acrescimo_percentual: Number(p.acrescimo_percentual) || 0,
        valor_unitario_final: Number(p.valor_unitario_final) || 0,
        valor_total_final: Number(p.valor_total_final) || 0,
        fator_efetivo: Number(p.fator_efetivo) || 1,
        comissao_percentual: Number(p.comissao_percentual) || 0,
        valor_comissao_estimada: Number(p.valor_comissao_estimada) || 0,
        valor_comissao_bruta: Number(p.valor_comissao_bruta) || Number(p.valor_comissao_estimada) || 0,
        comissao_bruta_percentual: Number(p.comissao_bruta_percentual) || Number(p.comissao_percentual) || 0,
        valor_dsr: Number(p.valor_dsr) || 0,
        valor_fgts: Number(p.valor_fgts) || 0,
        valor_inss: Number(p.valor_inss) || 0,
        valor_demais: Number(p.valor_demais) || 0,
        comissao_liquida_percentual: Number(p.comissao_liquida_percentual) || 0,
        valor_comissao_liquida: Number(p.valor_comissao_liquida) || 0,
        despesa_operacional_percentual: Number(p.despesa_operacional_percentual) || 0,
        valor_despesa_operacional: Number(p.valor_despesa_operacional) || 0,
        valor_despesas_venda: Number(p.valor_despesas_venda) || 0,
        despesas_venda_percentual: Number(p.despesas_venda_percentual) || 0,
        lucro_unitario_estimado: Number(p.lucro_unitario_estimado) || 0,
        margem_estimada: Number(p.margem_estimada) || 0,
        commercial_policy_id: p.commercial_policy_id,
        nome_politica: p.nome_politica,
        fator_limite_politica: p.fator_limite_politica ? Number(p.fator_limite_politica) : null,
        valor_instalacao: Number(p.valor_instalacao) || 0,
        instalacao_inclusa: Boolean(p.instalacao_inclusa),
        valor_produtos: Number(p.valor_produtos) || 0,
        valor_servicos_instalacao: Number(p.valor_servicos_instalacao) || 0,
        requer_aprovacao: Boolean(p.requer_aprovacao),
        motivo_aprovacao: p.motivo_aprovacao,
        origem_preco: 'TABELA'
      };

      if (Boolean(p.requer_aprovacao)) {
        setIsApproved(false);
        setApproverName('');
        setBudgetStatus('EM_LANCAMENTO');
      }

      setItems(prev => [...prev, newRow]);
    } catch (err: any) {
      console.error('Erro ao calcular precificação do kit:', err);
      setError(err.response?.data?.detail || 'Erro ao precificar kit selecionado.');
    }
  };

  const recalculateItemPricing = (
    index: number,
    changes: {
      valor_final?: number;
      desconto_percentual?: number;
      acrescimo_percentual?: number;
      quantidade?: number;
    }
  ) => {
    const row = items[index];
    if (!row) return;

    let nextOrigem: 'VALOR_FINAL' | 'DESCONTO' | 'ACRESCIMO' | 'TABELA' = row.origem_preco || 'VALOR_FINAL';
    if (changes.valor_final !== undefined) {
      nextOrigem = 'VALOR_FINAL';
    } else if (changes.desconto_percentual !== undefined && changes.desconto_percentual > 0) {
      nextOrigem = 'DESCONTO';
    } else if (changes.acrescimo_percentual !== undefined && changes.acrescimo_percentual > 0) {
      nextOrigem = 'ACRESCIMO';
    } else if (
      (changes.desconto_percentual !== undefined && changes.desconto_percentual === 0 && (changes.acrescimo_percentual ?? 0) === 0) ||
      (changes.acrescimo_percentual !== undefined && changes.acrescimo_percentual === 0 && (changes.desconto_percentual ?? 0) === 0)
    ) {
      nextOrigem = 'TABELA';
    }

    // Local immediate feedback
    const updatedRow: ExpressItemRow = { ...row, ...changes, origem_preco: nextOrigem, isCalculating: true };
    if (changes.valor_final !== undefined) {
      updatedRow.valor_unitario_final = changes.valor_final;
      updatedRow.valor_total_final = changes.valor_final * (updatedRow.quantidade || 1);
    } else if (changes.quantidade !== undefined) {
      updatedRow.quantidade = changes.quantidade;
      updatedRow.valor_total_final = (updatedRow.valor_unitario_final || 0) * changes.quantidade;
    }
    const newItems = [...items];
    newItems[index] = updatedRow;
    setItems(newItems);

    const timerKey = `item_${index}`;
    if (debounceTimers.current[timerKey]) {
      clearTimeout(debounceTimers.current[timerKey]);
    }

    debounceTimers.current[timerKey] = setTimeout(async () => {
      try {
        const effQty = changes.quantidade !== undefined ? changes.quantidade : row.quantidade;
        const effValorFinal =
          nextOrigem === 'VALOR_FINAL'
            ? (changes.valor_final !== undefined ? changes.valor_final : row.valor_unitario_final)
            : undefined;
        const effDesconto =
          nextOrigem === 'DESCONTO'
            ? (changes.desconto_percentual !== undefined ? changes.desconto_percentual : row.desconto_percentual)
            : nextOrigem === 'TABELA'
            ? 0
            : undefined;
        const effAcrescimo =
          nextOrigem === 'ACRESCIMO'
            ? (changes.acrescimo_percentual !== undefined ? changes.acrescimo_percentual : row.acrescimo_percentual)
            : nextOrigem === 'TABELA'
            ? 0
            : undefined;

        const payload = {
          opportunity_kit_id: row.opportunity_kit_id,
          sales_budget_id: budgetIdParam || null,
          sales_team_id: salesTeamId || null,
          valor_final: effValorFinal,
          desconto_percentual: effDesconto,
          acrescimo_percentual: effAcrescimo,
          quantidade: effQty
        };

        const res = await api.post(`/sales-budgets/express/calculate-pricing`, payload);
        const p = res.data;

        setItems(curr => {
          const arr = [...curr];
          if (arr[index]) {
            arr[index] = {
              ...arr[index],
              quantidade: Number(p.quantidade) || 1,
              custo_unitario: Number(p.custo_unitario) || 0,
              valor_unitario_base: Number(p.valor_unitario_base) || 0,
              desconto_percentual: Number(p.desconto_percentual) || 0,
              acrescimo_percentual: Number(p.acrescimo_percentual) || 0,
              valor_unitario_final: Number(p.valor_unitario_final) || 0,
              valor_total_final: Number(p.valor_total_final) || 0,
              fator_efetivo: Number(p.fator_efetivo) || 1,
              comissao_percentual: Number(p.comissao_percentual) || 0,
              valor_comissao_estimada: Number(p.valor_comissao_estimada) || 0,
              valor_comissao_bruta: Number(p.valor_comissao_bruta) || Number(p.valor_comissao_estimada) || 0,
              comissao_bruta_percentual: Number(p.comissao_bruta_percentual) || Number(p.comissao_percentual) || 0,
              valor_dsr: Number(p.valor_dsr) || 0,
              valor_fgts: Number(p.valor_fgts) || 0,
              valor_inss: Number(p.valor_inss) || 0,
              valor_demais: Number(p.valor_demais) || 0,
              comissao_liquida_percentual: Number(p.comissao_liquida_percentual) || 0,
              valor_comissao_liquida: Number(p.valor_comissao_liquida) || 0,
              despesa_operacional_percentual: Number(p.despesa_operacional_percentual) || 0,
              valor_despesa_operacional: Number(p.valor_despesa_operacional) || 0,
              valor_despesas_venda: Number(p.valor_despesas_venda) || 0,
              despesas_venda_percentual: Number(p.despesas_venda_percentual) || 0,
              lucro_unitario_estimado: Number(p.lucro_unitario_estimado) || 0,
              margem_estimada: Number(p.margem_estimada) || 0,
              commercial_policy_id: p.commercial_policy_id,
              nome_politica: p.nome_politica,
              fator_limite_politica: p.fator_limite_politica ? Number(p.fator_limite_politica) : null,
        valor_instalacao: Number(p.valor_instalacao) || 0,
        instalacao_inclusa: Boolean(p.instalacao_inclusa),
        valor_produtos: Number(p.valor_produtos) || 0,
        valor_servicos_instalacao: Number(p.valor_servicos_instalacao) || 0,
              requer_aprovacao: Boolean(p.requer_aprovacao),
              motivo_aprovacao: p.motivo_aprovacao,
              origem_preco: nextOrigem,
              isCalculating: false
            };
          }
          if (Boolean(p.requer_aprovacao)) {
            setIsApproved(false);
            setApproverName('');
            setBudgetStatus('EM_LANCAMENTO');
          }
          return arr;
        });
        setHasUnsavedDrvChanges(true);
      } catch (err: any) {
        console.error('Erro no cálculo dinâmico:', err);
        setItems(curr => {
          const arr = [...curr];
          if (arr[index]) arr[index].isCalculating = false;
          return arr;
        });
      }
    }, 400);
  };

  const handleRemoveItem = (index: number) => {
    setItems(prev => prev.filter((_, i) => i !== index));
    setHasUnsavedDrvChanges(true);
  };

  const canViewDrv = useMemo(() => {
    if (!user) return false;
    const rolesUpper = (user.roles || []).map((r: any) =>
      String(typeof r === 'string' ? r : r.role || r.name || '').toUpperCase()
    );
    return rolesUpper.some((r: string) => ['ADMIN', 'ADMINISTRADOR', 'DIRETORIA'].includes(r));
  }, [user]);

  const loadExpressDre = async (targetBudgetId?: string) => {
    const bId = targetBudgetId || budgetIdParam;
    if (!bId) return;
    setLoadingDre(true);
    try {
      const res = await api.get(`/sales-budgets/${bId}/drv`);
      setDreData(res.data);
    } catch (err: any) {
      console.error('Erro ao carregar DRV da Venda Express:', err);
      setError(err.response?.data?.detail || 'Erro ao carregar o Demonstrativo de Resultado (DRV) da venda.');
    } finally {
      setLoadingDre(false);
    }
  };

  const handleDownloadExpressDrePdf = async () => {
    if (!budgetIdParam) return;
    setDownloadingDrePdf(true);
    try {
      const res = await api.get(`/sales-budgets/${budgetIdParam}/reports/drv`, {
        responseType: 'blob',
      });
      const url = window.URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }));
      const link = document.createElement('a');
      link.href = url;
      const safeNum = (numeroOrcamento || budgetIdParam).replace(/[\\/]/g, '_');
      link.setAttribute('download', `DRV_Venda_Express_${safeNum}.pdf`);
      document.body.appendChild(link);
      link.click();
      link.parentNode?.removeChild(link);
      window.URL.revokeObjectURL(url);
    } catch (err: any) {
      console.error('Erro ao exportar PDF do DRV:', err);
      setError('Erro ao gerar o PDF do Demonstrativo de Resultado (DRV).');
    } finally {
      setDownloadingDrePdf(false);
    }
  };

  useEffect(() => {
    if (activeViewTab === 'DRV' && budgetIdParam && canViewDrv && !dreData && !loadingDre) {
      loadExpressDre(budgetIdParam);
    }
  }, [activeViewTab, budgetIdParam, canViewDrv]);

  const handleSaveExpressSale = async () => {
    setError('');
    setSuccessMsg('');

    if (!customerId && !customerSearch.trim()) {
      setError('Informe ao menos o nome do cliente para salvar a venda express.');
      return;
    }
    if (items.length === 0) {
      setError('Adicione pelo menos 1 Kit à venda.');
      return;
    }

    // Cancela timers pendentes de debounce para garantir que o valor recém-digitado não sofra corrida
    Object.keys(debounceTimers.current).forEach((k) => {
      clearTimeout(debounceTimers.current[k]);
      delete debounceTimers.current[k];
    });

    setSaving(true);
    try {
      const payload = {
        budget_id: budgetIdParam || undefined,
        customer_id: customerId || null,
        customer_nome: customerSearch.trim() || null,
        sales_team_id: salesTeamId || null,
        vendedor_id: vendedorId || user?.id,
        forma_pagamento_id: formaPagamentoId || null,
        titulo: titulo || 'Venda Express',
        observacoes: observacoes || undefined,
        proposal_custom_groupings: proposalCustomGroupings,
        items: items.map(item => {
          const isPctMode = item.origem_preco === 'DESCONTO' || item.origem_preco === 'ACRESCIMO';
          return {
            opportunity_kit_id: item.opportunity_kit_id,
            quantidade: item.quantidade,
            valor_final: isPctMode ? null : item.valor_unitario_final,
            desconto_percentual: item.origem_preco === 'DESCONTO' ? item.desconto_percentual : 0,
            acrescimo_percentual: item.origem_preco === 'ACRESCIMO' ? item.acrescimo_percentual : 0,
            fator_efetivo: item.fator_efetivo,
            commercial_policy_id: item.commercial_policy_id || null
          };
        })
      };

      const res = await api.post(`/sales-budgets/express/save`, payload);
      const savedBudget = res.data;
      setSuccessMsg(`Venda Express gravada com sucesso! Proposta Nº ${savedBudget.numero_orcamento}`);
      setNumeroOrcamento(savedBudget.numero_orcamento);
      setBudgetVersion(savedBudget.versao || 1);

      if (savedBudget.proposal_custom_groupings) {
        setProposalCustomGroupings(
          (savedBudget.proposal_custom_groupings || []).filter((g: any) => typeof g === 'object' && !g.is_express && g.nome_grupo)
        );
      }

      setHasUnsavedDrvChanges(false);

      if (!budgetIdParam && savedBudget.id) {
        setTimeout(() => {
          navigate(`/comercial/vendas-express/${savedBudget.id}`, { replace: true });
        }, 800);
      } else if (budgetIdParam) {
        await loadBudgetForEdit(budgetIdParam);
        if (canViewDrv && (dreData || activeViewTab === 'DRV')) {
          await loadExpressDre(budgetIdParam);
        }
      }
    } catch (err: any) {
      console.error('Erro ao salvar venda express:', err);
      setError(err.response?.data?.detail || 'Erro ao salvar a venda express.');
    } finally {
      setSaving(false);
    }
  };

  const loadAuditHistory = async () => {
    const bId = budgetIdParam;
    if (!bId) return;
    setLoadingHistory(true);
    try {
      const res = await api.get(`/sales-budgets/${bId}/history-diffs`);
      setHistoryRecords(res.data || []);
      setIsHistoryDrawerOpen(true);
    } catch (err) {
      console.error('Erro ao carregar histórico:', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  const handleReloadKitAfterEdit = async (kitId: string) => {
    try {
      const rowsToUpdate: number[] = [];
      items.forEach((item, idx) => {
        if (item.opportunity_kit_id === kitId) {
          rowsToUpdate.push(idx);
        }
      });

      for (const idx of rowsToUpdate) {
        const row = items[idx];
        const res = await api.post(`/sales-budgets/express/calculate-pricing`, {
          opportunity_kit_id: kitId,
          sales_budget_id: budgetIdParam || null,
          sales_team_id: salesTeamId || null,
          quantidade: row.quantidade,
          desconto_percentual: row.origem_preco === 'DESCONTO' ? row.desconto_percentual : 0,
          acrescimo_percentual: row.origem_preco === 'ACRESCIMO' ? row.acrescimo_percentual : 0
        });
        const p = res.data;
        setItems(curr => {
          const arr = [...curr];
          if (arr[idx]) {
            arr[idx] = {
              ...arr[idx],
              nome_kit: p.nome_kit || arr[idx].nome_kit,
              tipo_contrato: p.tipo_contrato || arr[idx].tipo_contrato,
              tipo_precificacao: p.tipo_precificacao || arr[idx].tipo_precificacao,
              quantidade: Number(p.quantidade) || 1,
              custo_unitario: Number(p.custo_unitario) || 0,
              valor_unitario_base: Number(p.valor_unitario_base) || 0,
              desconto_percentual: Number(p.desconto_percentual) || 0,
              acrescimo_percentual: Number(p.acrescimo_percentual) || 0,
              valor_unitario_final: Number(p.valor_unitario_final) || 0,
              valor_total_final: Number(p.valor_total_final) || 0,
              fator_efetivo: Number(p.fator_efetivo) || 1,
              comissao_percentual: Number(p.comissao_percentual) || 0,
              valor_comissao_estimada: Number(p.valor_comissao_estimada) || 0,
              valor_comissao_bruta: Number(p.valor_comissao_bruta) || Number(p.valor_comissao_estimada) || 0,
              comissao_bruta_percentual: Number(p.comissao_bruta_percentual) || Number(p.comissao_percentual) || 0,
              valor_dsr: Number(p.valor_dsr) || 0,
              valor_fgts: Number(p.valor_fgts) || 0,
              valor_inss: Number(p.valor_inss) || 0,
              valor_demais: Number(p.valor_demais) || 0,
              comissao_liquida_percentual: Number(p.comissao_liquida_percentual) || 0,
              valor_comissao_liquida: Number(p.valor_comissao_liquida) || 0,
              despesa_operacional_percentual: Number(p.despesa_operacional_percentual) || 0,
              valor_despesa_operacional: Number(p.valor_despesa_operacional) || 0,
              valor_despesas_venda: Number(p.valor_despesas_venda) || 0,
              despesas_venda_percentual: Number(p.despesas_venda_percentual) || 0,
              lucro_unitario_estimado: Number(p.lucro_unitario_estimado) || 0,
              margem_estimada: Number(p.margem_estimada) || 0,
              commercial_policy_id: p.commercial_policy_id,
              nome_politica: p.nome_politica,
              fator_limite_politica: p.fator_limite_politica ? Number(p.fator_limite_politica) : null,
        valor_instalacao: Number(p.valor_instalacao) || 0,
        instalacao_inclusa: Boolean(p.instalacao_inclusa),
        valor_produtos: Number(p.valor_produtos) || 0,
        valor_servicos_instalacao: Number(p.valor_servicos_instalacao) || 0,
              requer_aprovacao: Boolean(p.requer_aprovacao),
              motivo_aprovacao: p.motivo_aprovacao,
              isCalculating: false
            };
          }
          if (Boolean(p.requer_aprovacao)) {
            setIsApproved(false);
            setApproverName('');
            setBudgetStatus('EM_LANCAMENTO');
          }
          return arr;
        });
      }
    } catch (err) {
      console.error('Erro ao recarregar kit após edição de composição:', err);
    }
  };

  const handleRefreshStockAndCosts = async () => {
    if (items.length === 0) return;
    setRefreshingStockAndCosts(true);
    setError('');
    setSuccessMsg('');
    try {
      const updatedRows: ExpressItemRow[] = [];
      let anyNeedsApproval = false;

      for (const row of items) {
        const res = await api.post(`/sales-budgets/express/calculate-pricing`, {
          opportunity_kit_id: row.opportunity_kit_id,
          sales_budget_id: budgetIdParam || null,
          sales_team_id: salesTeamId || null,
          quantidade: row.quantidade,
          desconto_percentual: 0,
          acrescimo_percentual: 0
        });
        const p = res.data;
        if (Boolean(p.requer_aprovacao)) {
          anyNeedsApproval = true;
        }
        updatedRows.push({
          ...row,
          nome_kit: p.nome_kit || row.nome_kit,
          tipo_contrato: p.tipo_contrato || row.tipo_contrato,
          tipo_precificacao: p.tipo_precificacao || row.tipo_precificacao,
          quantidade: Number(p.quantidade) || 1,
          custo_unitario: Number(p.custo_unitario) || 0,
          valor_unitario_base: Number(p.valor_unitario_base) || 0,
          desconto_percentual: Number(p.desconto_percentual) || 0,
          acrescimo_percentual: Number(p.acrescimo_percentual) || 0,
          valor_unitario_final: Number(p.valor_unitario_final) || 0,
          valor_total_final: Number(p.valor_total_final) || 0,
          fator_efetivo: Number(p.fator_efetivo) || 1,
          comissao_percentual: Number(p.comissao_percentual) || 0,
          valor_comissao_estimada: Number(p.valor_comissao_estimada) || 0,
          valor_comissao_bruta: Number(p.valor_comissao_bruta) || Number(p.valor_comissao_estimada) || 0,
          comissao_bruta_percentual: Number(p.comissao_bruta_percentual) || Number(p.comissao_percentual) || 0,
          valor_dsr: Number(p.valor_dsr) || 0,
          valor_fgts: Number(p.valor_fgts) || 0,
          valor_inss: Number(p.valor_inss) || 0,
          valor_demais: Number(p.valor_demais) || 0,
          comissao_liquida_percentual: Number(p.comissao_liquida_percentual) || 0,
          valor_comissao_liquida: Number(p.valor_comissao_liquida) || 0,
          despesa_operacional_percentual: Number(p.despesa_operacional_percentual) || 0,
          valor_despesa_operacional: Number(p.valor_despesa_operacional) || 0,
          valor_despesas_venda: Number(p.valor_despesas_venda) || 0,
          despesas_venda_percentual: Number(p.despesas_venda_percentual) || 0,
          lucro_unitario_estimado: Number(p.lucro_unitario_estimado) || 0,
          margem_estimada: Number(p.margem_estimada) || 0,
          commercial_policy_id: p.commercial_policy_id,
          nome_politica: p.nome_politica,
          fator_limite_politica: p.fator_limite_politica ? Number(p.fator_limite_politica) : null,
        valor_instalacao: Number(p.valor_instalacao) || 0,
        instalacao_inclusa: Boolean(p.instalacao_inclusa),
        valor_produtos: Number(p.valor_produtos) || 0,
        valor_servicos_instalacao: Number(p.valor_servicos_instalacao) || 0,
          requer_aprovacao: Boolean(p.requer_aprovacao),
          motivo_aprovacao: p.motivo_aprovacao,
          isCalculating: false
        });
      }

      setItems(updatedRows);
      if (anyNeedsApproval) {
        setIsApproved(false);
        setApproverName('');
        setBudgetStatus('EM_LANCAMENTO');
      }

      if (budgetIdParam && !isFinalized && (customerId || customerSearch.trim())) {
        const savePayload = {
          budget_id: budgetIdParam,
          customer_id: customerId || null,
          customer_nome: customerSearch.trim() || null,
          sales_team_id: salesTeamId || null,
          vendedor_id: vendedorId || user?.id,
          forma_pagamento_id: formaPagamentoId || null,
          titulo: titulo || 'Venda Express',
          observacoes: observacoes || undefined,
          proposal_custom_groupings: proposalCustomGroupings,
          items: updatedRows.map(item => ({
            opportunity_kit_id: item.opportunity_kit_id,
            quantidade: item.quantidade,
            valor_final: item.valor_unitario_final,
            desconto_percentual: item.desconto_percentual,
            acrescimo_percentual: item.acrescimo_percentual,
            fator_efetivo: item.fator_efetivo,
            commercial_policy_id: item.commercial_policy_id || null
          }))
        };
        await api.post(`/sales-budgets/express/save`, savePayload);
        setHasUnsavedDrvChanges(false);
        await loadBudgetForEdit(budgetIdParam);
        if (canViewDrv && (dreData || activeViewTab === 'DRV')) {
          await loadExpressDre(budgetIdParam);
        }
        setSuccessMsg('Estoque/Orçamentos de Compra revalidados e custos/preços dos kits atualizados com sucesso!');
      } else {
        setHasUnsavedDrvChanges(true);
        setSuccessMsg('Custos e preços dos kits atualizados a partir dos Orçamentos de Compra e Estoque ERP vigentes!');
      }
      setTimeout(() => setSuccessMsg(''), 6000);
    } catch (err: any) {
      console.error('Erro ao revalidar estoque e atualizar custos:', err);
      setError(err.response?.data?.detail || 'Erro ao revalidar estoque e atualizar os custos dos kits.');
    } finally {
      setRefreshingStockAndCosts(false);
    }
  };

  // Helper & Totals
  const isRecorrencia = (tipo?: string) => {
    const t = (tipo || '').toUpperCase();
    return t === 'LOCACAO' || t === 'COMODATO' || t.includes('LOCAC') || t.includes('COMOD');
  };

  const handleOpenKitModal = (tab: 'VENDA' | 'RECORRENCIA') => {
    setActiveKitTab(tab);
    if (tab === 'VENDA') {
      setKitModalConfig({
        isOpen: true,
        title: 'Selecionar Kit de Venda',
        allowedTypes: ['VENDA_EQUIPAMENTOS', 'VENDA', 'INSTALACAO']
      });
    } else {
      setKitModalConfig({
        isOpen: true,
        title: 'Selecionar Kit de Recorrência Mensal (Locação / Comodato)',
        allowedTypes: ['LOCACAO', 'COMODATO']
      });
    }
  };

  const handleOpenCreateKitModal = (tab: 'VENDA' | 'RECORRENCIA') => {
    setActiveKitTab(tab);
    setCreateKitTipoContrato(tab === 'VENDA' ? 'VENDA_EQUIPAMENTOS' : 'LOCACAO');
    setShowCreateKitModal(true);
  };

  const isFinalized = useMemo(() => {
    return ['EM_CADASTRO_CLIENTE', 'GANHO', 'ENVIADO_ERP', 'PERDIDO'].includes(budgetStatus);
  }, [budgetStatus]);

  const isErpFullySynced = Boolean(insideSyncInfo.insideOrcamentoId && insideSyncInfo.insideSyncedAt);
  const isErpPartialSync = Boolean(insideSyncInfo.insideOrcamentoId && !insideSyncInfo.insideSyncedAt);
  const canSendToErp = budgetStatus === 'GANHO' && onboardingLink?.status === 'APROVADO' && !isErpFullySynced && !isErpPartialSync;
  const showOnboardingPanel = Boolean(onboardingLink) || ['EM_CADASTRO_CLIENTE', 'GANHO', 'ENVIADO_ERP'].includes(budgetStatus);

  const hasItemsRequiringApproval = useMemo(() => {
    return items.some(i => Boolean(i.requer_aprovacao));
  }, [items]);

  const isPendingApproval = useMemo(() => {
    if (isFinalized || isApproved) return false;
    return Boolean(hasItemsRequiringApproval || budgetStatus === 'EM_APROVACAO_INTERNA');
  }, [hasItemsRequiringApproval, isApproved, isFinalized, budgetStatus]);

  const isValidEmail = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v.trim());
  const isValidPhone = (v: string) => v.replace(/\D/g, '').length >= 10;

  const openFinalizeModal = () => {
    setFinalizeStatus('GANHO');
    setMotivoPerda('');
    setFinalizeModalError('');
    setRecipientWhatsapp(onboardingLink?.recipient_whatsapp || customerContact.telefone || '');
    setRecipientEmail(onboardingLink?.recipient_email || customerContact.email || '');
    setIsFinalizeModalOpen(true);
  };

  const describeDispatch = (data: any): { text: string; hasFailure: boolean; anySucceeded: boolean } => {
    const parts: string[] = [];
    let hasFailure = false;
    let anySucceeded = false;
    if (data?.whatsapp_dispatch) {
      if (data.whatsapp_dispatch.sent) {
        anySucceeded = true;
        parts.push(`WhatsApp enviado (${data.whatsapp_dispatch.recipient_phone || ''})`);
      } else {
        hasFailure = true;
        const isNoWa = data.whatsapp_dispatch.code === 'NO_WHATSAPP' || data.whatsapp_dispatch.delivery_status === 'NO_WHATSAPP';
        parts.push(
          isNoWa
            ? `WhatsApp: ${data.whatsapp_dispatch.error || 'Número informado não possui conta no WhatsApp'}`
            : `WhatsApp falhou${data.whatsapp_dispatch.error ? `: ${data.whatsapp_dispatch.error}` : ''}`
        );
      }
    }
    if (data?.email_dispatch) {
      if (data.email_dispatch.dispatched) {
        anySucceeded = true;
        parts.push(`E-mail aceito pelo servidor (${data.email_dispatch.recipient_email || ''})`);
      } else {
        hasFailure = true;
        parts.push(`E-mail falhou${data.email_dispatch.error ? `: ${data.email_dispatch.error}` : ''}`);
      }
    }
    return { text: parts.join(' • '), hasFailure, anySucceeded };
  };

  const refreshDeliveryStatus = async (checkBounces = false) => {
    if (!budgetIdParam) return;
    if (checkBounces) setRefreshingDelivery(true);
    try {
      const res = await api.get(`/sales-budgets/express/${budgetIdParam}/onboarding-status`, {
        params: checkBounces ? { check_bounces: true } : undefined,
      });
      if (res.data?.onboarding_link) {
        setOnboardingLink(res.data.onboarding_link);
      }
      if (res.data?.proposal_delivery) {
        setProposalDelivery(res.data.proposal_delivery);
      }
      if (res.data?.budget_status && res.data.budget_status !== budgetStatus) {
        setBudgetStatus(res.data.budget_status);
      }
    } catch {
      // ignore transient polling error
    } finally {
      if (checkBounces) setRefreshingDelivery(false);
    }
  };

  useEffect(() => {
    if (!budgetIdParam) return;
    const hasActiveOnboarding = Boolean(onboardingLink && onboardingLink.status !== 'APROVADO');
    const hasActiveProposal = Boolean(proposalDelivery?.has_dispatches || budgetStatus === 'EM_APROVACAO_CLIENTE');
    if (!hasActiveOnboarding && !hasActiveProposal) return;
    const timer = setInterval(() => {
      refreshDeliveryStatus(false);
    }, 8000);
    return () => clearInterval(timer);
  }, [budgetIdParam, onboardingLink?.id, onboardingLink?.status, proposalDelivery?.total_dispatches, budgetStatus]);

  const handleCopyOnboardingLink = async () => {
    if (!onboardingLink?.public_url) return;
    try {
      await navigator.clipboard.writeText(onboardingLink.public_url);
      setSuccessMsg('Link da Ficha Cadastral copiado para a área de transferência.');
      setTimeout(() => setSuccessMsg(''), 3000);
    } catch {
      window.prompt('Copie o link da Ficha Cadastral:', onboardingLink.public_url);
    }
  };

  const openResendModal = () => {
    setResendModalError('');
    setRecipientWhatsapp(onboardingLink?.recipient_whatsapp || customerContact.telefone || '');
    setRecipientEmail(onboardingLink?.recipient_email || customerContact.email || '');
    setIsResendModalOpen(true);
  };

  const handleResendOnboarding = async () => {
    if (!budgetIdParam) return;
    setResendModalError('');
    const hasPhone = recipientWhatsapp.trim().length > 0;
    const hasMail = recipientEmail.trim().length > 0;
    if (!hasPhone && !hasMail) {
      setResendModalError('Informe o WhatsApp e/ou o e-mail do cliente.');
      return;
    }
    if (hasPhone && !isValidPhone(recipientWhatsapp)) {
      setResendModalError('WhatsApp inválido. Informe DDD + número (ex: 65 99999-9999).');
      return;
    }
    if (hasMail && !isValidEmail(recipientEmail)) {
      setResendModalError('E-mail do cliente inválido.');
      return;
    }
    setResendingOnboarding(true);
    setError('');
    try {
      const res = await api.post(`/sales-budgets/express/${budgetIdParam}/resend-onboarding`, {
        recipient_whatsapp: hasPhone ? recipientWhatsapp.trim() : null,
        recipient_email: hasMail ? recipientEmail.trim() : null,
        frontend_origin: window.location.origin,
      });
      const dispatch = describeDispatch(res.data);
      await loadBudgetForEdit(budgetIdParam);
      if (dispatch.hasFailure && !dispatch.anySucceeded) {
        setResendModalError(dispatch.text || 'Falha no disparo. Corrija o contato e tente novamente.');
      } else if (dispatch.hasFailure && dispatch.anySucceeded) {
        setIsResendModalOpen(false);
        setError(`Envio parcial — um dos canais falhou: ${dispatch.text}`);
      } else {
        setIsResendModalOpen(false);
        setSuccessMsg(`${res.data.message || 'Link reenviado!'}${dispatch.text ? ` ${dispatch.text}.` : ''}`);
        setTimeout(() => setSuccessMsg(''), 8000);
      }
    } catch (err: any) {
      setResendModalError(err.response?.data?.detail || 'Erro ao reenviar o link da Ficha Cadastral.');
    } finally {
      setResendingOnboarding(false);
    }
  };

  const runErpPrecheck = async (): Promise<boolean> => {
    if (!budgetIdParam) return false;
    setPrecheckLoading(true);
    setError('');
    setErpSendError('');
    try {
      const res = await api.get(`/sales-budgets/express/${budgetIdParam}/erp-precheck`);
      setErpPrecheck(res.data);
      if (res.data?.ready) {
        setErpSendError('');
        setInsideSyncInfo(prev => ({ ...prev, insideLastError: null }));
      }
      return Boolean(res.data?.ready);
    } catch (err: any) {
      setErpSendError(err.response?.data?.detail || 'Erro ao executar a pré-validação do envio ao ERP.');
      return false;
    } finally {
      setPrecheckLoading(false);
    }
  };

  const handleSavePrecheckFix = async () => {
    if (!budgetIdParam) return;
    const payload: Record<string, number> = {};
    if (fixVendedorCode.trim()) payload.vendedor_codigo_service = Number(fixVendedorCode);
    if (fixFormaPagamentoCode.trim()) payload.forma_pagamento_codigo_service = Number(fixFormaPagamentoCode);
    if (Object.keys(payload).length === 0) {
      setErpSendError('Informe ao menos um código para corrigir.');
      return;
    }
    setPrecheckSaving(true);
    setErpSendError('');
    try {
      const res = await api.post(`/sales-budgets/express/${budgetIdParam}/erp-precheck/fix`, payload);
      setSuccessMsg(res.data?.message || 'Correção aplicada.');
      setTimeout(() => setSuccessMsg(''), 6000);
      setFixVendedorCode('');
      setFixFormaPagamentoCode('');
      await runErpPrecheck();
    } catch (err: any) {
      setErpSendError(err.response?.data?.detail || 'Erro ao salvar a correção.');
    } finally {
      setPrecheckSaving(false);
    }
  };

  const handleResetPartialErp = async () => {
    if (!budgetIdParam) return;
    setResettingPartialErp(true);
    setErpSendError('');
    setError('');
    try {
      const res = await api.post(`/sales-budgets/express/${budgetIdParam}/erp-reset-partial`);
      setSuccessMsg(res.data?.message || 'Envio parcial descartado. Você já pode reenviar ao Inside ERP.');
      setTimeout(() => setSuccessMsg(''), 7000);
      await loadBudgetForEdit(budgetIdParam);
    } catch (err: any) {
      const detail = err.response?.data?.detail || 'Erro ao descartar envio parcial.';
      setErpSendError(detail);
    } finally {
      setResettingPartialErp(false);
    }
  };

  const handleRetryPartialItems = async () => {
    if (!budgetIdParam) return;
    setRetryingPartialItems(true);
    setErpSendError('');
    setError('');
    try {
      const res = await api.post(`/sales-budgets/express/${budgetIdParam}/erp-retry-items`);
      setErpPrecheck(null);
      setSuccessMsg(res.data?.message || 'Itens vinculados com sucesso ao orçamento no Inside ERP!');
      setTimeout(() => setSuccessMsg(''), 7000);
      await loadBudgetForEdit(budgetIdParam);
    } catch (err: any) {
      const detail = err.response?.data?.detail || 'Erro ao tentar vincular itens no orçamento existente.';
      setErpSendError(detail);
      await loadBudgetForEdit(budgetIdParam);
    } finally {
      setRetryingPartialItems(false);
    }
  };

  const handleSendToErp = async () => {
    if (!budgetIdParam || !canSendToErp) return;
    const isReady = await runErpPrecheck();
    if (!isReady) return;
    setSelectedDiaVencimento(prev => prev ?? 10);
    setIsErpConfirmModalOpen(true);
  };

  const handleConfirmSendToErp = async () => {
    if (!budgetIdParam || !canSendToErp) return;
    const hasMensalidade = (erpPrecheck?.totals?.valor_mensal_recorrencia || 0) > 0;
    if (hasMensalidade && ![5, 10, 15, 25].includes(Number(selectedDiaVencimento))) {
      setErpSendError('Selecione o dia de vencimento da mensalidade (5, 10, 15 ou 25).');
      return;
    }
    setSendingErp(true);
    setError('');
    setErpSendError('');
    try {
      const res = await api.post(
        `/sales-budgets/express/${budgetIdParam}/send-to-erp`,
        hasMensalidade ? { dia_vencimento: selectedDiaVencimento } : {}
      );
      setIsErpConfirmModalOpen(false);
      setErpPrecheck(null);
      setSuccessMsg(res.data?.message || 'Venda Express enviada ao Inside ERP com sucesso!');
      setTimeout(() => setSuccessMsg(''), 7000);
      await loadBudgetForEdit(budgetIdParam);
    } catch (err: any) {
      setIsErpConfirmModalOpen(false);
      const detail = err.response?.data?.detail || 'Erro ao enviar a venda ao Inside ERP.';
      setError(detail);
      setErpSendError(detail);
      await loadBudgetForEdit(budgetIdParam);
    } finally {
      setSendingErp(false);
    }
  };

  const handleOpenAuthModal = () => {
    setAuthError('');
    setManagerEmail('');
    setManagerPassword('');
    setShowConfirmApprovalModal(false);
    setIsAuthModalOpen(true);
  };

  const handleValidateManagerCredentials = () => {
    setAuthError('');
    if (!managerEmail.trim() || !managerPassword.trim()) {
      setAuthError('Preencha o e-mail e senha do gerente/administrador.');
      return;
    }
    setShowConfirmApprovalModal(true);
  };

  const handleConfirmAuthorizeManager = async () => {
    if (!budgetIdParam) {
      setError('Salve a venda express antes de autorizar.');
      return;
    }
    setAuthLoading(true);
    setAuthError('');
    try {
      const res = await api.post(`/sales-budgets/express/${budgetIdParam}/authorize-manager`, {
        email: managerEmail.trim(),
        password: managerPassword,
        motivo: 'Autorização de margem por gerência na Venda Express'
      });
      setIsApproved(true);
      setBudgetStatus('APROVADO');
      setApproverName(res.data.approver_name || 'Gerência');
      setShowConfirmApprovalModal(false);
      setIsAuthModalOpen(false);
      setSuccessMsg(res.data.message || 'Venda autorizada com sucesso pela Gerência!');
      setTimeout(() => setSuccessMsg(''), 4000);
      await loadBudgetForEdit(budgetIdParam);
    } catch (err: any) {
      console.error('Erro ao autorizar venda:', err);
      setAuthError(err.response?.data?.detail || 'Erro ao validar credenciais da gerência.');
      setShowConfirmApprovalModal(false);
    } finally {
      setAuthLoading(false);
    }
  };

  const executeFinalizeSale = async (overrideCustomerId?: string) => {
    if (!budgetIdParam) {
      setError('Salve as alterações da venda antes de finalizar.');
      return;
    }
    setFinalizing(true);
    setError('');
    try {
      const effectiveCustomerId = overrideCustomerId || customerId || undefined;
      const isWin = finalizeStatus === 'GANHO';
      const res = await api.post(`/sales-budgets/express/${budgetIdParam}/finalize`, {
        status: finalizeStatus,
        motivo_perda: !isWin ? motivoPerda.trim() : undefined,
        customer_id: effectiveCustomerId,
        recipient_whatsapp: isWin ? (recipientWhatsapp.trim() || null) : undefined,
        recipient_email: isWin ? (recipientEmail.trim() || null) : undefined,
        frontend_origin: isWin ? window.location.origin : undefined,
      });
      setBudgetStatus(isWin ? 'EM_CADASTRO_CLIENTE' : 'PERDIDO');
      setPendingWinAfterCustomerCreate(false);
      const dispatch = isWin ? describeDispatch(res.data) : { text: '', hasFailure: false, anySucceeded: true };
      await loadBudgetForEdit(budgetIdParam);
      if (isWin && dispatch.hasFailure && !dispatch.anySucceeded) {
        setFinalizeModalError(
          `A venda foi registrada, porém nenhum envio pôde ser entregue: ${dispatch.text}. Corrija abaixo e clique em Confirmar para reenviar.`
        );
      } else if (isWin && dispatch.hasFailure) {
        setIsFinalizeModalOpen(false);
        setError(`Venda Ganha registrada com alerta em um dos canais: ${dispatch.text}`);
      } else {
        setIsFinalizeModalOpen(false);
        setSuccessMsg(
          isWin
            ? `Venda Ganha! Link da Ficha Cadastral gerado.${dispatch.text ? ` ${dispatch.text}.` : ''}`
            : (res.data.message || 'Venda Express registrada como Oportunidade Perdida.')
        );
        setTimeout(() => setSuccessMsg(''), 7000);
      }
      return;
    } catch (err: any) {
      console.error('Erro ao finalizar venda express:', err);
      setError(err.response?.data?.detail || 'Erro ao finalizar a venda express.');
    } finally {
      setFinalizing(false);
    }
  };

  const handleFinalizeSale = async () => {
    if (!budgetIdParam) {
      setError('Salve as alterações da venda antes de finalizar.');
      return;
    }
    if (finalizeStatus === 'GANHO' && isPendingApproval) {
      setError('Esta venda necessita de autorização da Gerência antes de ser finalizada como Ganha.');
      return;
    }
    if (finalizeStatus === 'PERDIDO' && !motivoPerda.trim()) {
      setError('Informe o motivo da perda da venda.');
      return;
    }
    setFinalizeModalError('');
    if (finalizeStatus === 'GANHO') {
      const hasPhone = recipientWhatsapp.trim() !== '';
      const hasEmail = recipientEmail.trim() !== '';
      if (!hasPhone && !hasEmail) {
        setFinalizeModalError('Informe o WhatsApp e/ou e-mail do cliente para envio da Ficha Cadastral.');
        return;
      }
      if (hasPhone && !isValidPhone(recipientWhatsapp)) {
        setFinalizeModalError('WhatsApp inválido. Informe DDD + número (ex: 65 99999-9999).');
        return;
      }
      if (hasEmail && !isValidEmail(recipientEmail)) {
        setFinalizeModalError('E-mail do cliente inválido.');
        return;
      }
    }
    await executeFinalizeSale();
  };

  const availableKitsForGrouping: ProposalKitInfo[] = useMemo(() => {
    return items.map((item, idx) => ({
      id: item.opportunity_kit_id || `item_${idx}`,
      nome: item.nome_kit || `Kit ${idx + 1}`,
      tipo: isRecorrencia(item.tipo_contrato) ? 'LOCACAO' : 'VENDA',
      valorMensal: isRecorrencia(item.tipo_contrato) ? item.valor_total_final : undefined,
      valorTotal: !isRecorrencia(item.tipo_contrato) ? item.valor_total_final : undefined,
    }));
  }, [items]);

  const handleSaveGroupings = async (updatedGroupings: ProposalKitGroup[]) => {
    setProposalCustomGroupings(updatedGroupings);
    setIsGroupingModalOpen(false);
    if (budgetIdParam) {
      try {
        await api.patch(`/sales-budgets/${budgetIdParam}/header`, {
          proposal_custom_groupings: updatedGroupings,
        });
        setSuccessMsg('Agrupamentos da proposta salvos com sucesso!');
        setTimeout(() => setSuccessMsg(''), 3000);
      } catch (err: any) {
        console.error('Erro ao sincronizar agrupamentos:', err);
        setError('Erro ao salvar agrupamentos: ' + (err.response?.data?.detail || err.message));
      }
    }
  };

  const handleSaveAndGenerateGroupings = async (updatedGroupings: ProposalKitGroup[]) => {
    setProposalCustomGroupings(updatedGroupings);
    setIsGroupingModalOpen(false);
    if (!budgetIdParam) {
      alert('Salve as alterações da venda antes de emitir a proposta.');
      return;
    }
    if (isPendingApproval) {
      setError('Esta venda possui kits com fator abaixo do limite e necessita de autorização da Gerência por senha antes de emitir a proposta.');
      return;
    }
    try {
      setGeneratingProposal(true);
      await api.patch(`/sales-budgets/${budgetIdParam}/header`, {
        proposal_custom_groupings: updatedGroupings,
      });
      await handleGenerateCommercialProposal();
    } catch (err: any) {
      console.error('Erro ao salvar agrupamentos e gerar proposta:', err);
      alert('Erro ao salvar agrupamentos e gerar proposta: ' + (err.response?.data?.detail || err.message));
    } finally {
      setGeneratingProposal(false);
    }
  };

  const handleGenerateCommercialProposal = async () => {
    const bId = budgetIdParam;
    if (!bId || !activeCompanyId) {
      alert('Salve as alterações da venda antes de emitir a proposta.');
      return;
    }
    if (isPendingApproval) {
      setError('Esta venda possui kits com fator abaixo do limite e necessita de autorização da Gerência por senha antes de emitir a proposta.');
      return;
    }

    // Se houver alterações pendentes na tela e a venda não estiver finalizada, salva antes de gerar a proposta
    if (hasUnsavedDrvChanges && !isFinalized && items.length > 0) {
      setGeneratingProposal(true);
      try {
        await handleSaveExpressSale();
      } catch {
        setGeneratingProposal(false);
        return;
      }
      setGeneratingProposal(false);
    }

    setIsProposalModalOpen(true);
  };

  // Items mapped with original index
  const itemsWithIndex = items.map((item, originalIndex) => ({ ...item, originalIndex }));
  const vendaItems = itemsWithIndex.filter(i => !isRecorrencia(i.tipo_contrato));
  const recorrenciaItems = itemsWithIndex.filter(i => isRecorrencia(i.tipo_contrato));

  const currentTabItems = activeKitTab === 'VENDA' ? vendaItems : recorrenciaItems;

  const totalVenda = vendaItems.reduce((acc, curr) => acc + curr.valor_total_final, 0);
  const totalRecorrencia = recorrenciaItems.reduce((acc, curr) => acc + curr.valor_total_final, 0);
  const totalInstalacaoSeparada = items.reduce((acc, curr) => {
    if (curr.tipo_contrato === 'INSTALACAO') return acc + curr.valor_total_final;
    if (isRecorrencia(curr.tipo_contrato)) {
      return acc + (!curr.instalacao_inclusa ? Number(curr.valor_instalacao || 0) : 0);
    }
    if (Number(curr.valor_produtos || 0) > 0 && Number(curr.valor_servicos_instalacao || 0) > 0) {
      return acc + Number(curr.valor_servicos_instalacao || 0);
    }
    return acc;
  }, 0);
  const totalInstalacaoEmbutida = recorrenciaItems.reduce(
    (acc, curr) => acc + (curr.instalacao_inclusa ? Number(curr.valor_instalacao || 0) : 0),
    0
  );
  const totalProdutosVenda = Math.max(0, totalVenda - items.reduce((acc, curr) => {
    if (curr.tipo_contrato === 'INSTALACAO') return acc + curr.valor_total_final;
    if (!isRecorrencia(curr.tipo_contrato) && Number(curr.valor_produtos || 0) > 0 && Number(curr.valor_servicos_instalacao || 0) > 0) {
      return acc + Number(curr.valor_servicos_instalacao || 0);
    }
    return acc;
  }, 0));
  const totalDespesasVenda = items.reduce((acc, curr) => acc + (curr.valor_despesas_venda ?? curr.valor_comissao_estimada), 0);
  const totalQtdVenda = vendaItems.reduce((acc, curr) => acc + curr.quantidade, 0);
  const totalQtdRecorrencia = recorrenciaItems.reduce((acc, curr) => acc + curr.quantidade, 0);
  const hasPendingApproval = items.some(i => i.requer_aprovacao);

  const selectedTeam = salesTeams.find(t => t.id === salesTeamId);

  const filteredVendedores: { id: string; name: string }[] = useMemo(() => {
    if (!salesTeamId || !salesTeams.length) return allUsers;
    const currentTeam = salesTeams.find(t => t.id === salesTeamId);
    if (!currentTeam || !currentTeam.members || currentTeam.members.length === 0) {
      return allUsers;
    }
    const memberIds = new Set(currentTeam.members.map((m: any) => String(m.user_id)));
    const list = allUsers.filter(u => memberIds.has(String(u.id)));
    return list.length > 0 ? list : allUsers;
  }, [salesTeamId, salesTeams, allUsers]);

  useEffect(() => {
    if (filteredVendedores.length > 0) {
      const isCurrentValid = filteredVendedores.some((v: { id: string; name: string }) => String(v.id) === String(vendedorId));
      if (!isCurrentValid) {
        const userInFiltered = filteredVendedores.find((v: { id: string; name: string }) => String(v.id) === String(user?.id));
        setVendedorId(userInFiltered ? userInFiltered.id : filteredVendedores[0].id);
      }
    }
  }, [filteredVendedores, vendedorId, user?.id]);

  const formatCurrency = (val: number) => {
    return new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(val || 0);
  };

  if (loading) {
    return (
      <div className="p-12 text-center text-text-muted flex flex-col items-center justify-center space-y-3">
        <RefreshCw className="w-8 h-8 animate-spin text-brand-primary" />
        <p className="font-medium">Carregando Venda Express...</p>
      </div>
    );
  }

  if (accessDenied) {
    return (
      <div className="max-w-xl mx-auto my-16 p-8 bg-bg-card border border-amber-500/20 rounded-2xl shadow-xl text-center space-y-4">
        <div className="w-14 h-14 bg-amber-500/10 text-amber-500 rounded-2xl flex items-center justify-center mx-auto">
          <AlertTriangle className="w-8 h-8" />
        </div>
        <h2 className="text-xl font-bold text-text-primary">Acesso Restrito à Venda Express</h2>
        <p className="text-sm text-text-muted">
          Apenas colaboradores vinculados a uma <strong>Equipe de Vendas habilitada para Venda Express</strong> possuem permissão para acessar esta tela.
        </p>
        <p className="text-xs text-text-muted bg-bg-subtle/50 p-3 rounded-lg border border-border-subtle">
          Solicite ao administrador da empresa para vincular seu usuário a uma equipe com a opção <strong>"Habilitar para Venda Express"</strong> em <em>Cadastros &gt; Empresas &gt; Equipes de Venda</em>.
        </p>
        <div className="pt-2">
          <Button onClick={() => navigate('/comercial/vendas-express')} className="bg-brand-primary text-white font-bold px-6 py-2.5 rounded-xl">
            Voltar para Vendas Express
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="w-full max-w-full px-4 sm:px-6 lg:px-8 space-y-6 pb-20 animate-fadeIn">
      {/* Top Breadcrumb & Title Bar */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-border-subtle">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/comercial/vendas-express')}
            className="p-2 text-text-muted hover:text-text-primary hover:bg-bg-subtle rounded-lg transition-colors"
            title="Voltar para Vendas Express"
          >
            <ArrowLeft className="w-5 h-5" />
          </button>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-500/10 text-amber-600 border border-amber-500/20">
                <Zap className="w-3.5 h-3.5" />
                Venda Express / Varejo
              </span>
              {numeroOrcamento && (
                <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded bg-bg-surface border border-border-subtle text-text-primary">
                  {numeroOrcamento} (v{budgetVersion})
                </span>
              )}
              {warsLabInfo && (
                <span
                  className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/25"
                  title={`Projeto Wars Lab: ${warsLabInfo.id_externo} | Versão ${warsLabInfo.last_versao}`}
                >
                  Wars Lab · v{warsLabInfo.last_versao}
                </span>
              )}
              {/* Status Badge */}
              {budgetStatus === 'EM_APROVACAO_CLIENTE' && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-indigo-500/10 text-indigo-600 border border-indigo-500/20">
                  <Send className="w-3.5 h-3.5" />
                  EM APROVAÇÃO DO CLIENTE
                </span>
              )}
              {budgetStatus === 'EM_CADASTRO_CLIENTE' && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-cyan-500/10 text-cyan-700 border border-cyan-500/20">
                  <FileText className="w-3.5 h-3.5" />
                  VENDA GANHA — EM CADASTRO / ATUALIZAÇÃO CADASTRAL
                </span>
              )}
              {budgetStatus === 'GANHO' && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-500/10 text-emerald-600 border border-emerald-500/20">
                  <CheckCircle2 className="w-3.5 h-3.5" />
                  APROVADO — FICHA CADASTRAL CONCLUÍDA
                </span>
              )}
              {budgetStatus === 'ENVIADO_ERP' && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-600 text-white border border-emerald-700">
                  <Send className="w-3.5 h-3.5" />
                  ENVIADO AO ERP
                </span>
              )}
              {budgetStatus === 'PERDIDO' && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-rose-500/10 text-rose-600 border border-rose-500/20">
                  <XCircle className="w-3.5 h-3.5" />
                  OPORTUNIDADE PERDIDA
                </span>
              )}
              {isApproved && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-blue-500/10 text-blue-600 border border-blue-500/20" title={`Aprovado por ${approverName || 'Gerência'}`}>
                  <ShieldCheck className="w-3.5 h-3.5" />
                  APROVADO PELA GERÊNCIA {approverName ? `(${approverName})` : ''}
                </span>
              )}
              {isPendingApproval && (
                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-500/10 text-amber-600 border border-amber-500/30 animate-pulse">
                  <AlertTriangle className="w-3.5 h-3.5" />
                  REQUER AUTORIZAÇÃO DA GERÊNCIA
                </span>
              )}
            </div>
            <h1 className="text-2xl font-bold text-text-primary mt-1">
              {budgetIdParam ? `Editar Venda Express: ${numeroOrcamento || titulo}` : 'Novo Lançamento de Venda Express'}
            </h1>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Botão de Autorizar Venda (Gerência por Senha) */}
          {isPendingApproval && (
            <button
              type="button"
              onClick={handleOpenAuthModal}
              className="flex items-center gap-2 px-3.5 py-2 text-sm font-bold text-white bg-amber-600 hover:bg-amber-700 border border-amber-600 rounded-lg shadow-sm transition-all"
              title="Autorizar Venda por Senha da Gerência"
            >
              <KeyRound className="w-4 h-4" />
              <span>Autorizar Venda</span>
            </button>
          )}

          {budgetIdParam && (
            <>
              {/* Junção dos Kits */}
              <button
                type="button"
                onClick={() => setIsGroupingModalOpen(true)}
                className="flex items-center gap-2 px-3.5 py-2 text-sm font-medium text-text-primary bg-bg-card hover:bg-bg-subtle border border-border-subtle rounded-lg shadow-sm transition-all"
                title="Agrupar e juntar kits para a proposta comercial"
              >
                <Layers className="w-4 h-4 text-purple-600 dark:text-purple-400" />
                <span>Junção dos Kits</span>
                {proposalCustomGroupings.length > 0 && (
                  <span className="bg-purple-100 dark:bg-purple-900/40 text-purple-700 dark:text-purple-300 text-xs font-semibold px-2 py-0.5 rounded-full">
                    {proposalCustomGroupings.length}
                  </span>
                )}
              </button>

              {/* Reenviar Preços ao Wars Lab (quando originado do Wars Lab Projetos) */}
              {warsLabInfo && budgetIdParam && (
                <button
                  type="button"
                  disabled={sendingWarsLabReturn}
                  onClick={async () => {
                    setSendingWarsLabReturn(true);
                    try {
                      const ret = await warsLabApi.sendReturn(budgetIdParam, 'precificado', `Readequado no Cerberus (${numeroOrcamento})`);
                      alert(`Preços reenviados ao Wars Lab com sucesso! Itens precificados: ${ret?.itens_precificados ?? 'OK'}`);
                    } catch (err: any) {
                      alert(err?.response?.data?.detail || 'Erro ao reenviar preços para o Wars Lab.');
                    } finally {
                      setSendingWarsLabReturn(false);
                    }
                  }}
                  className="flex items-center gap-2 px-3.5 py-2 text-sm font-semibold border border-sky-500/40 bg-sky-500/10 text-sky-700 dark:text-sky-300 hover:bg-sky-500/20 rounded-lg shadow-sm transition-all disabled:opacity-60"
                  title="Enviar valores unitários atualizados para o Wars Lab Projetos"
                >
                  {sendingWarsLabReturn ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  <span>Reenviar Preços Wars Lab</span>
                </button>
              )}

              {/* Imprimir Proposta */}
              <button
                type="button"
                onClick={handleGenerateCommercialProposal}
                disabled={generatingProposal || isPendingApproval}
                className={`flex items-center gap-2 px-3.5 py-2 text-sm font-medium border rounded-lg shadow-sm transition-all ${
                  isPendingApproval
                    ? 'opacity-60 cursor-not-allowed bg-bg-surface text-text-muted border-border-subtle'
                    : 'text-text-primary bg-bg-card hover:bg-bg-subtle border-border-subtle'
                }`}
                title={
                  isPendingApproval
                    ? 'Proposta bloqueada: Requer autorização da gerência por senha.'
                    : 'Imprimir Proposta Comercial'
                }
              >
                {generatingProposal ? (
                  <Loader2 className="w-4 h-4 animate-spin text-brand-primary" />
                ) : isPendingApproval ? (
                  <Lock className="w-4 h-4 text-amber-500" />
                ) : (
                  <Printer className="w-4 h-4 text-brand-primary" />
                )}
                <span>Imprimir Proposta</span>
              </button>

              {/* DRV da Venda */}
              {canViewDrv && (
                <button
                  type="button"
                  onClick={() => setActiveViewTab(prev => (prev === 'DRV' ? 'VENDA_FORM' : 'DRV'))}
                  className={`flex items-center gap-2 px-3.5 py-2 text-sm font-semibold border rounded-lg shadow-sm transition-all ${
                    activeViewTab === 'DRV'
                      ? 'bg-emerald-600 text-white border-emerald-600'
                      : 'text-emerald-700 dark:text-emerald-400 bg-emerald-500/10 hover:bg-emerald-500/20 border-emerald-500/30'
                  }`}
                  title="Visualizar Demonstrativo de Resultado de Venda (DRV)"
                >
                  <TrendingUp className="w-4 h-4" />
                  <span>DRV da Venda</span>
                </button>
              )}

              {/* Histórico & Auditoria */}
              <button
                type="button"
                onClick={loadAuditHistory}
                disabled={loadingHistory}
                className="flex items-center gap-2 px-3.5 py-2 text-sm font-medium text-text-primary bg-bg-card hover:bg-bg-subtle border border-border-subtle rounded-lg shadow-sm transition-all"
              >
                <History className="w-4 h-4 text-brand-primary" />
                <span>Histórico & Auditoria</span>
              </button>

              {/* Finalizar Venda Express */}
              {!isFinalized && (
                <button
                  type="button"
                  onClick={openFinalizeModal}
                  disabled={isPendingApproval}
                  className={`flex items-center gap-2 px-3.5 py-2 text-sm font-semibold rounded-lg shadow-sm transition-all ${
                    isPendingApproval
                      ? 'opacity-50 cursor-not-allowed bg-bg-surface text-text-muted border border-border-subtle'
                      : 'bg-emerald-600 hover:bg-emerald-700 text-white shadow-emerald-600/20'
                  }`}
                  title={
                    isPendingApproval
                      ? 'Venda requer autorização da gerência antes de ser finalizada'
                      : 'Finalizar Venda Express (Ganha ou Perdida)'
                  }
                >
                  <CheckCircle2 className="w-4 h-4" />
                  <span>Finalizar Venda Express</span>
                </button>
              )}

              {/* Enviar ao ERP (manual) */}
              {['EM_CADASTRO_CLIENTE', 'GANHO', 'ENVIADO_ERP'].includes(budgetStatus) && (
                <button
                  type="button"
                  onClick={handleSendToErp}
                  disabled={!canSendToErp || sendingErp}
                  className={`flex items-center gap-2 px-3.5 py-2 text-sm font-semibold rounded-lg shadow-sm transition-all ${
                    canSendToErp
                      ? 'bg-emerald-700 hover:bg-emerald-800 text-white'
                      : 'opacity-50 cursor-not-allowed bg-bg-surface text-text-muted border border-border-subtle'
                  }`}
                  title={
                    budgetStatus === 'ENVIADO_ERP'
                      ? 'Venda já enviada ao ERP'
                      : canSendToErp
                      ? 'Enviar esta venda ao ERP'
                      : 'Disponível após o preenchimento e aprovação da Ficha Cadastral'
                  }
                >
                  {sendingErp ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                  <span>{budgetStatus === 'ENVIADO_ERP' ? 'Enviado ao ERP' : 'Enviar ao ERP'}</span>
                </button>
              )}
            </>
          )}

          {!isFinalized && (
            <Button
              onClick={handleSaveExpressSale}
              disabled={saving}
              className="flex items-center gap-2 bg-brand-primary hover:bg-brand-primary/90 text-white shadow-md font-semibold px-5 py-2.5 rounded-lg"
            >
              {saving ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
              {budgetIdParam ? 'Salvar alterações de venda' : 'Salvar Venda Express'}
            </Button>
          )}
        </div>
      </div>

      {/* Alerts */}
      {error && (
        <div className="p-4 bg-brand-danger/10 border border-brand-danger/20 text-brand-danger rounded-xl text-sm font-medium flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}
      {successMsg && (
        <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 text-emerald-600 rounded-xl text-sm font-medium flex items-center gap-2">
          <CheckCircle2 className="w-5 h-5 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Alerta de Pendência de Estoque ERP / Orçamento de Compra */}
      {stockValidation?.is_blocking && !isFinalized && (
        <div className="p-4 bg-amber-500/10 border border-amber-500/30 text-amber-900 dark:text-amber-200 rounded-xl text-xs sm:text-sm space-y-2">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5">
            <div className="flex items-center gap-2 font-bold">
              <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
              <span>Atenção: Pendência de Saldo/Custo ERP ou Orçamento de Compra Vigente</span>
            </div>
            {items.length > 0 && (
              <button
                type="button"
                onClick={handleRefreshStockAndCosts}
                disabled={refreshingStockAndCosts || saving}
                className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg text-xs font-bold bg-amber-600 hover:bg-amber-700 text-white shadow-sm transition-colors disabled:opacity-60 shrink-0"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${refreshingStockAndCosts ? 'animate-spin' : ''}`} />
                <span>{refreshingStockAndCosts ? 'Revalidando e atualizando...' : 'Revalidar Estoque & Atualizar Custos'}</span>
              </button>
            )}
          </div>
          <p className="whitespace-pre-line leading-relaxed pl-7 text-xs opacity-95">
            {stockValidation.blocking_message}
          </p>
        </div>
      )}

      {/* Workflow da Venda Express */}
      {budgetIdParam && (
        <div className="bg-bg-card border border-border-subtle rounded-2xl px-5 py-4 shadow-sm">
          {budgetStatus === 'PERDIDO' ? (
            <div className="flex items-center gap-2 text-sm font-bold text-rose-600">
              <XCircle className="w-4 h-4" /> Workflow encerrado — Oportunidade Perdida
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-bold uppercase tracking-wider text-text-muted mr-2">Workflow</span>
              {(() => {
                const currentIdx = Math.max(0, WORKFLOW_STEPS.findIndex(s => s.statuses.includes(budgetStatus)));
                return WORKFLOW_STEPS.map((step, idx) => {
                  const done = idx < currentIdx || budgetStatus === 'ENVIADO_ERP';
                  const active = idx === currentIdx && budgetStatus !== 'ENVIADO_ERP';
                  return (
                    <div key={step.key} className="flex items-center gap-2">
                      <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border ${
                        done
                          ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/30'
                          : active
                          ? 'bg-brand-primary text-white border-brand-primary'
                          : 'bg-bg-surface text-text-muted border-border-subtle'
                      }`}>
                        {done ? <Check className="w-3.5 h-3.5" /> : <span className="font-mono">{idx + 1}</span>}
                        <span>{step.label}</span>
                      </div>
                      {idx < WORKFLOW_STEPS.length - 1 && <span className="w-4 h-px bg-border-subtle" />}
                    </div>
                  );
                });
              })()}
            </div>
          )}
        </div>
      )}

      {/* Banner de Venda Finalizada (Somente Leitura) */}
      {isFinalized && (
        <div className={`p-4 border-2 rounded-2xl flex items-center gap-3.5 ${
          budgetStatus !== 'PERDIDO'
            ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-800 dark:text-emerald-300'
            : 'bg-rose-500/10 border-rose-500/30 text-rose-800 dark:text-rose-300'
        }`}>
          <div className={`p-2.5 text-white rounded-xl shadow-md shrink-0 ${
            budgetStatus !== 'PERDIDO' ? 'bg-emerald-600' : 'bg-rose-600'
          }`}>
            {budgetStatus !== 'PERDIDO' ? <CheckCircle2 className="w-5 h-5" /> : <XCircle className="w-5 h-5" />}
          </div>
          <div>
            <h3 className="font-bold text-base">
              {budgetStatus === 'PERDIDO'
                ? 'Oportunidade Perdida — Modo Somente Leitura'
                : budgetStatus === 'ENVIADO_ERP'
                ? 'Venda Express enviada ao ERP — Modo Somente Leitura'
                : 'Venda Ganha — Modo Somente Leitura'}
            </h3>
            <p className="text-sm opacity-90 mt-0.5">
              {budgetStatus === 'EM_CADASTRO_CLIENTE'
                ? 'Aguardando o cliente preencher/validar a Ficha Cadastral e a aprovação interna. Após aprovada, o botão "Enviar ao ERP" será liberado.'
                : budgetStatus === 'GANHO'
                ? 'Proposta e Ficha Cadastral aprovadas. A venda está pronta para ser enviada manualmente ao ERP.'
                : 'Os kits, preços e configurações estão bloqueados contra alterações, permanecendo disponíveis para emissão de proposta comercial e histórico de auditoria.'}
            </p>
          </div>
        </div>
      )}

      {/* Painel: Envio & Acompanhamento da Proposta Comercial ao Cliente */}
      {budgetIdParam && (Boolean(proposalDelivery?.has_dispatches) || budgetStatus === 'EM_APROVACAO_CLIENTE') && (
        <div className="bg-surface border border-sky-500/30 rounded-2xl p-6 shadow-sm space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-border-subtle pb-3">
            <div>
              <h2 className="text-base font-bold text-text-primary flex items-center gap-2">
                <Send className="w-4 h-4 text-sky-600" />
                Envio &amp; Acompanhamento da Proposta Comercial
              </h2>
              <p className="text-xs text-text-muted mt-0.5">
                {proposalDelivery?.last_sent_at ? (
                  <>
                    Último envio em <strong className="text-text-primary">{new Date(proposalDelivery.last_sent_at).toLocaleString('pt-BR')}</strong>
                    {proposalDelivery.last_sent_by && <> por <strong>{proposalDelivery.last_sent_by}</strong></>}
                  </>
                ) : (
                  'Aguardando envio da proposta comercial ao cliente.'
                )}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {proposalDelivery?.has_dispatches && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => refreshDeliveryStatus(true)}
                  disabled={refreshingDelivery}
                  className="text-xs flex items-center gap-1.5"
                  title="Atualizar recibos de entrega/leitura do WhatsApp e verificar devoluções ou abertura de E-mail"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${refreshingDelivery ? 'animate-spin' : ''}`} />
                  Verificar Entrega
                </Button>
              )}
              <Button
                type="button"
                variant="outline"
                onClick={handleGenerateCommercialProposal}
                disabled={generatingProposal}
                className="text-xs flex items-center gap-1.5"
              >
                <Printer className="w-3.5 h-3.5 text-sky-600" />
                {proposalDelivery?.has_dispatches ? 'Visualizar / Reenviar Proposta' : 'Enviar Proposta'}
              </Button>
            </div>
          </div>

          {proposalDelivery?.has_dispatches && (
            <div className="space-y-3">
              {/* Indicador Consolidado de Leitura da Proposta pelo Cliente */}
              <div
                className={`px-3.5 py-2.5 rounded-xl border text-xs flex flex-wrap items-center justify-between gap-2 ${
                  proposalDelivery.is_read_by_client
                    ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-800 dark:text-emerald-300'
                    : 'bg-surface border-border-subtle text-text-muted'
                }`}
              >
                <div className="flex items-center gap-2">
                  <Eye className={`w-4 h-4 shrink-0 ${proposalDelivery.is_read_by_client ? 'text-emerald-600' : 'text-text-muted'}`} />
                  {proposalDelivery.is_read_by_client ? (
                    <span>
                      <strong className="font-bold">Proposta visualizada pelo cliente!</strong>{' '}
                      {proposalDelivery.first_read_at && (
                        <>Primeira leitura confirmada em {new Date(proposalDelivery.first_read_at).toLocaleString('pt-BR')}</>
                      )}
                      {proposalDelivery.wa_is_read && proposalDelivery.email_is_read
                        ? ' (WhatsApp + E-mail)'
                        : proposalDelivery.wa_is_read
                        ? ' (WhatsApp)'
                        : proposalDelivery.email_is_read
                        ? ` (E-mail aberto ${proposalDelivery.email_open_count || 1}x)`
                        : ''}
                    </span>
                  ) : (
                    <span>Proposta enviada — aguardando confirmação de leitura pelo cliente (WhatsApp / E-mail).</span>
                  )}
                </div>
                <span className="font-mono font-bold text-[11px] px-2 py-0.5 rounded bg-black/5 dark:bg-white/10">
                  {proposalDelivery.total_dispatches || 0} envio(s)
                </span>
              </div>

              {/* Cards de Status de Entrega e Leitura por Canal */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                {/* Card WhatsApp da Proposta */}
                {(() => {
                  const wd = proposalDelivery.whatsapp_delivery;
                  const dStatus = wd?.delivery_status || wd?.status;
                  const isRead = dStatus === 'READ';
                  const isDelivered = dStatus === 'DELIVERED';
                  const isServerAck = dStatus === 'SERVER_ACK' || dStatus === 'SENT';
                  const isNoWa = dStatus === 'NO_WHATSAPP';
                  const isFailed = dStatus === 'FAILED' || isNoWa;

                  return (
                    <div
                      className={`p-3.5 rounded-xl border space-y-1.5 ${
                        isFailed
                          ? 'bg-rose-500/10 border-rose-500/30'
                          : isDelivered || isRead
                          ? 'bg-emerald-500/5 border-emerald-500/30'
                          : 'bg-surface border-border-subtle'
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <MessageCircle className={`w-4 h-4 shrink-0 ${isFailed ? 'text-rose-600' : 'text-emerald-600'}`} />
                        <span className="text-text-muted">WhatsApp:</span>
                        <strong className="text-text-primary">{wd?.recipient_phone || '—'}</strong>

                        <span
                          className={`ml-auto px-2 py-0.5 rounded-full font-bold text-[11px] whitespace-nowrap ${
                            isRead
                              ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30'
                              : isDelivered
                              ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30'
                              : isServerAck
                              ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30'
                              : isNoWa
                              ? 'bg-rose-600 text-white'
                              : isFailed
                              ? 'bg-rose-500/15 text-rose-600 border border-rose-500/30'
                              : 'bg-bg-deep text-text-muted'
                          }`}
                        >
                          {isRead
                            ? '✓✓ Lido pelo cliente'
                            : isDelivered
                            ? '✓✓ Entregue no celular'
                            : isServerAck
                            ? '✓ Enviado ao WhatsApp'
                            : isNoWa
                            ? '✕ Número sem WhatsApp'
                            : isFailed
                            ? '✕ Falha no envio'
                            : 'Não enviado'}
                        </span>
                      </div>

                      {wd?.error_message && (
                        <p className="text-[11px] text-rose-600 dark:text-rose-400 font-semibold flex items-start gap-1">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                          <span>{wd.error_message}</span>
                        </p>
                      )}
                      {!wd?.error_message && (wd?.read_at || wd?.delivered_at || wd?.sent_at) && (
                        <p className="text-[11px] text-text-muted">
                          {wd?.read_at
                            ? `PDF visualizado no WhatsApp em ${new Date(wd.read_at).toLocaleString('pt-BR')}`
                            : wd?.delivered_at
                            ? `Entregue no aparelho do cliente em ${new Date(wd.delivered_at).toLocaleString('pt-BR')}`
                            : `Despachado em ${new Date(wd.sent_at!).toLocaleString('pt-BR')} (aguardando aparelho receber)`}
                        </p>
                      )}
                    </div>
                  );
                })()}

                {/* Card E-mail da Proposta */}
                {(() => {
                  const ed = proposalDelivery.email_delivery;
                  const eStatus = ed?.status;
                  const isBounced = eStatus === 'BOUNCED';
                  const isFailed = eStatus === 'FAILED' || isBounced;
                  const isOpened = Boolean((ed?.open_count || 0) > 0 || ed?.first_opened_at);
                  const isSent = eStatus === 'SENT';
                  const isRetrying = eStatus === 'RETRYING' || eStatus === 'PENDING';

                  return (
                    <div
                      className={`p-3.5 rounded-xl border space-y-1.5 ${
                        isFailed
                          ? 'bg-rose-500/10 border-rose-500/30'
                          : isOpened || isSent
                          ? 'bg-emerald-500/5 border-emerald-500/30'
                          : 'bg-surface border-border-subtle'
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <Mail className={`w-4 h-4 shrink-0 ${isFailed ? 'text-rose-600' : 'text-sky-600'}`} />
                        <span className="text-text-muted">E-mail:</span>
                        <strong className="text-text-primary truncate">{ed?.recipient_email || '—'}</strong>

                        <span
                          className={`ml-auto px-2 py-0.5 rounded-full font-bold text-[11px] whitespace-nowrap shrink-0 ${
                            isBounced
                              ? 'bg-rose-600 text-white'
                              : isFailed
                              ? 'bg-rose-500/15 text-rose-600 border border-rose-500/30'
                              : isOpened
                              ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30'
                              : isSent
                              ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30'
                              : isRetrying
                              ? 'bg-amber-500/15 text-amber-700 border border-amber-500/30'
                              : 'bg-bg-deep text-text-muted'
                          }`}
                        >
                          {isBounced
                            ? '✕ E-mail Devolvido'
                            : isFailed
                            ? '✕ Erro no E-mail'
                            : isOpened
                            ? `✓✓ Lido pelo cliente (${ed?.open_count || 1}x)`
                            : isSent
                            ? '✓ Aceito pelo servidor'
                            : isRetrying
                            ? '⏳ Reenviando'
                            : 'Não enviado'}
                        </span>
                      </div>

                      {ed?.error_message && (
                        <p className="text-[11px] text-rose-600 dark:text-rose-400 font-semibold flex items-start gap-1">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                          <span>{ed.error_message}</span>
                        </p>
                      )}
                      {!ed?.error_message && (ed?.first_opened_at || ed?.sent_at) && (
                        <p className="text-[11px] text-text-muted">
                          {ed?.first_opened_at
                            ? `E-mail aberto pelo cliente em ${new Date(ed.first_opened_at).toLocaleString('pt-BR')}${
                                ed.last_opened_at && (ed.open_count || 0) > 1
                                  ? ` · Última abertura em ${new Date(ed.last_opened_at).toLocaleString('pt-BR')}`
                                  : ''
                              }`
                            : `Enviado em ${new Date(ed.sent_at!).toLocaleString('pt-BR')}${
                                ed.sender_email ? ` (${ed.sender_email})` : ''
                              }`}
                        </p>
                      )}
                    </div>
                  );
                })()}
              </div>
            </div>
          )}
        </div>
      )}

      {/* Painel: Ficha Cadastral & Documentos do Cliente */}
      {showOnboardingPanel && (
        <div className="bg-bg-card border border-cyan-500/30 rounded-2xl p-6 shadow-sm space-y-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 border-b border-border-subtle pb-3">
            <div>
              <h2 className="text-base font-bold text-text-primary flex items-center gap-2">
                <FileText className="w-4 h-4 text-cyan-600" />
                Ficha Cadastral &amp; Documentos do Cliente
              </h2>
              <p className="text-xs text-text-muted mt-0.5">
                Status: <strong className="text-text-primary">
                  {onboardingLink ? (ONBOARDING_STATUS_LABELS[onboardingLink.status] || onboardingLink.status) : 'Link ainda não gerado'}
                </strong>
                {onboardingLink?.submitted_at && <> • Preenchida em {new Date(onboardingLink.submitted_at).toLocaleString('pt-BR')}</>}
                {onboardingLink?.approved_at && <> • Aprovada em {new Date(onboardingLink.approved_at).toLocaleString('pt-BR')}</>}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {onboardingLink && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => refreshDeliveryStatus(true)}
                  disabled={refreshingDelivery}
                  className="text-xs flex items-center gap-1.5"
                  title="Atualizar recibos de WhatsApp, checar devoluções de e-mail (IMAP) e abertura do link"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${refreshingDelivery ? 'animate-spin' : ''}`} />
                  Verificar Entrega
                </Button>
              )}
              {onboardingLink?.public_url && (
                <>
                  <Button type="button" variant="outline" onClick={handleCopyOnboardingLink} className="text-xs flex items-center gap-1.5">
                    <Copy className="w-3.5 h-3.5" /> Copiar Link
                  </Button>
                  <a
                    href={
                      typeof window !== 'undefined' && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')
                        ? `${window.location.origin}/ficha-cadastral/${onboardingLink.token}`
                        : onboardingLink.public_url
                    }
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-xs font-medium flex items-center gap-1.5 px-3 py-2 rounded-lg border border-border-subtle hover:bg-bg-subtle text-text-primary"
                  >
                    <ExternalLink className="w-3.5 h-3.5" /> Abrir Ficha Externa
                  </a>
                </>
              )}
              {budgetStatus !== 'ENVIADO_ERP' && onboardingLink?.status !== 'APROVADO' && (
                <Button type="button" variant="outline" onClick={openResendModal} className="text-xs flex items-center gap-1.5">
                  <Send className="w-3.5 h-3.5" /> {onboardingLink ? 'Reenviar por WhatsApp / E-mail' : 'Gerar e Enviar Link'}
                </Button>
              )}
            </div>
          </div>

          {onboardingLink && (
            <div className="space-y-3">
              {/* Indicador de Abertura do Link pelo Cliente */}
              <div
                className={`px-3.5 py-2.5 rounded-xl border text-xs flex flex-wrap items-center justify-between gap-2 ${
                  (onboardingLink.open_count || 0) > 0
                    ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-800 dark:text-emerald-300'
                    : 'bg-bg-surface border-border-subtle text-text-muted'
                }`}
              >
                <div className="flex items-center gap-2">
                  <Eye className={`w-4 h-4 shrink-0 ${(onboardingLink.open_count || 0) > 0 ? 'text-emerald-600' : 'text-text-muted'}`} />
                  {(onboardingLink.open_count || 0) > 0 ? (
                    <span>
                      <strong className="font-bold">Link visualizado pelo cliente!</strong>{' '}
                      Primeira abertura em {onboardingLink.first_opened_at ? new Date(onboardingLink.first_opened_at).toLocaleString('pt-BR') : '—'}
                      {onboardingLink.last_opened_at && (onboardingLink.open_count || 0) > 1 && (
                        <> · Último acesso em {new Date(onboardingLink.last_opened_at).toLocaleString('pt-BR')}</>
                      )}
                    </span>
                  ) : (
                    <span>Link da Ficha Cadastral ainda não foi aberto pelo cliente.</span>
                  )}
                </div>
                <span className="font-mono font-bold text-[11px] px-2 py-0.5 rounded bg-black/5 dark:bg-white/10">
                  {onboardingLink.open_count || 0} acesso(s)
                </span>
              </div>

              {/* Cards de Status de Entrega por Canal */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                {/* Card WhatsApp */}
                {(() => {
                  const wd = onboardingLink.whatsapp_delivery;
                  const dStatus = wd?.delivery_status || wd?.status;
                  const isRead = dStatus === 'READ';
                  const isDelivered = dStatus === 'DELIVERED';
                  const isServerAck = dStatus === 'SERVER_ACK' || dStatus === 'SENT';
                  const isNoWa = dStatus === 'NO_WHATSAPP';
                  const isFailed = dStatus === 'FAILED' || isNoWa;

                  return (
                    <div
                      className={`p-3.5 rounded-xl border space-y-1.5 ${
                        isFailed
                          ? 'bg-rose-500/10 border-rose-500/30'
                          : isDelivered || isRead
                          ? 'bg-emerald-500/5 border-emerald-500/30'
                          : 'bg-bg-surface border-border-subtle'
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <MessageCircle className={`w-4 h-4 shrink-0 ${isFailed ? 'text-rose-600' : 'text-emerald-600'}`} />
                        <span className="text-text-muted">WhatsApp:</span>
                        <strong className="text-text-primary">{onboardingLink.recipient_whatsapp || '—'}</strong>

                        <span
                          className={`ml-auto px-2 py-0.5 rounded-full font-bold text-[11px] whitespace-nowrap ${
                            isRead
                              ? 'bg-sky-500/15 text-sky-700 dark:text-sky-300 border border-sky-500/30'
                              : isDelivered
                              ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30'
                              : isServerAck
                              ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300 border border-amber-500/30'
                              : isNoWa
                              ? 'bg-rose-600 text-white'
                              : isFailed
                              ? 'bg-rose-500/15 text-rose-600 border border-rose-500/30'
                              : 'bg-bg-deep text-text-muted'
                          }`}
                        >
                          {isRead
                            ? '✓✓ Lido pelo cliente'
                            : isDelivered
                            ? '✓✓ Entregue no celular'
                            : isServerAck
                            ? '✓ Enviado ao WhatsApp'
                            : isNoWa
                            ? '✕ Número sem WhatsApp'
                            : isFailed
                            ? '✕ Falha no envio'
                            : 'Não enviado'}
                        </span>
                      </div>

                      {wd?.error_message && (
                        <p className="text-[11px] text-rose-600 dark:text-rose-400 font-semibold flex items-start gap-1">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                          <span>{wd.error_message}</span>
                        </p>
                      )}
                      {!wd?.error_message && (wd?.read_at || wd?.delivered_at || wd?.sent_at || onboardingLink.whatsapp_sent_at) && (
                        <p className="text-[11px] text-text-muted">
                          {wd?.read_at
                            ? `Visualizado no WhatsApp em ${new Date(wd.read_at).toLocaleString('pt-BR')}`
                            : wd?.delivered_at
                            ? `Confirmado no aparelho do cliente em ${new Date(wd.delivered_at).toLocaleString('pt-BR')}`
                            : `Despachado em ${new Date((wd?.sent_at || onboardingLink.whatsapp_sent_at)!).toLocaleString('pt-BR')} (aguardando aparelho receber)`}
                        </p>
                      )}
                    </div>
                  );
                })()}

                {/* Card E-mail */}
                {(() => {
                  const ed = onboardingLink.email_delivery;
                  const eStatus = ed?.status;
                  const isBounced = eStatus === 'BOUNCED';
                  const isFailed = eStatus === 'FAILED' || isBounced;
                  const isSent = eStatus === 'SENT';
                  const isRetrying = eStatus === 'RETRYING' || eStatus === 'PENDING';

                  return (
                    <div
                      className={`p-3.5 rounded-xl border space-y-1.5 ${
                        isFailed
                          ? 'bg-rose-500/10 border-rose-500/30'
                          : isSent
                          ? 'bg-emerald-500/5 border-emerald-500/30'
                          : 'bg-bg-surface border-border-subtle'
                      }`}
                    >
                      <div className="flex items-center gap-2">
                        <Mail className={`w-4 h-4 shrink-0 ${isFailed ? 'text-rose-600' : 'text-brand-primary'}`} />
                        <span className="text-text-muted">E-mail:</span>
                        <strong className="text-text-primary truncate">{onboardingLink.recipient_email || '—'}</strong>

                        <span
                          className={`ml-auto px-2 py-0.5 rounded-full font-bold text-[11px] whitespace-nowrap shrink-0 ${
                            isBounced
                              ? 'bg-rose-600 text-white'
                              : isFailed
                              ? 'bg-rose-500/15 text-rose-600 border border-rose-500/30'
                              : isSent
                              ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-500/30'
                              : isRetrying
                              ? 'bg-amber-500/15 text-amber-700 border border-amber-500/30'
                              : 'bg-bg-deep text-text-muted'
                          }`}
                        >
                          {isBounced
                            ? '✕ E-mail Devolvido'
                            : isFailed
                            ? '✕ Erro no E-mail'
                            : isSent
                            ? '✓ Aceito pelo servidor'
                            : isRetrying
                            ? '⟳ Tentando envio...'
                            : 'Não enviado'}
                        </span>
                      </div>

                      {ed?.error_message && (
                        <p className="text-[11px] text-rose-600 dark:text-rose-400 font-semibold flex items-start gap-1">
                          <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                          <span>{ed.error_message}</span>
                        </p>
                      )}
                      {!ed?.error_message && (ed?.sent_at || onboardingLink.email_sent_at) && (
                        <p className="text-[11px] text-text-muted">
                          Servidor de destino aceitou em {new Date((ed?.sent_at || onboardingLink.email_sent_at)!).toLocaleString('pt-BR')}
                        </p>
                      )}
                    </div>
                  );
                })()}
              </div>
            </div>
          )}

          {onboardingLink && (
            <div className="space-y-2">
              <p className="text-[11px] font-bold uppercase tracking-wider text-text-muted flex items-center gap-1.5">
                <UploadCloud className="w-3.5 h-3.5" /> Documentos anexados pelo cliente ({onboardingLink.attachments?.length || 0})
              </p>
              {(onboardingLink.attachments || []).length === 0 ? (
                <p className="text-xs text-text-muted italic">Nenhum documento anexado até o momento.</p>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                  {onboardingLink.attachments.map(att => (
                    <a
                      key={att.id}
                      href={resolveMediaUrl(att.file_url)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="p-2.5 rounded-lg border border-border-subtle bg-bg-surface hover:border-brand-primary/40 flex items-center gap-2 text-xs"
                    >
                      <FileText className="w-4 h-4 text-brand-primary shrink-0" />
                      <div className="min-w-0">
                        <p className="font-semibold text-text-primary truncate">{att.doc_label}</p>
                        <p className="text-text-muted truncate">{att.file_name}</p>
                      </div>
                      <ExternalLink className="w-3.5 h-3.5 ml-auto text-text-muted shrink-0" />
                    </a>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Diagnóstico / Status da Sincronização Inside ERP */}
          {isErpFullySynced && (
            <div className="p-3.5 rounded-xl border border-emerald-500/40 bg-emerald-500/10 flex flex-wrap items-center justify-between gap-2 text-xs text-emerald-800 dark:text-emerald-300">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>
                  <strong className="font-bold">Sincronizado com Inside ERP (Empresa 1 — Stelmat):</strong>{' '}
                  Orçamento Inside (CodInterno) <strong className="font-mono">#{insideSyncInfo.insideOrcamentoId}</strong>
                  {insideSyncInfo.insideProspectId ? (
                    <> • Prospect Inside <strong className="font-mono">#{insideSyncInfo.insideProspectId}</strong></>
                  ) : null}
                  {insideSyncInfo.insideClienteId ? (
                    <> • Cliente Inside <strong className="font-mono">#{insideSyncInfo.insideClienteId}</strong></>
                  ) : null}
                </span>
              </div>
              {insideSyncInfo.insideSyncedAt && (
                <span className="font-mono text-[11px] opacity-80">
                  {new Date(insideSyncInfo.insideSyncedAt).toLocaleString('pt-BR')}
                </span>
              )}
            </div>
          )}

          {isErpPartialSync && (
            <div className="p-4 rounded-xl border border-amber-500/40 bg-amber-500/10 text-xs text-amber-900 dark:text-amber-200 space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-bold text-sm">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
                  Envio Parcial — Orçamento Inside (CodInterno #{insideSyncInfo.insideOrcamentoId}) aguardando Status Aberto ("A")
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    onClick={handleRetryPartialItems}
                    disabled={retryingPartialItems || resettingPartialErp}
                    className="text-xs bg-emerald-700 hover:bg-emerald-800 text-white font-bold flex items-center gap-1.5"
                  >
                    {retryingPartialItems ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                    Vincular Itens no Orçamento #{insideSyncInfo.insideOrcamentoId}
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    onClick={handleResetPartialErp}
                    disabled={resettingPartialErp || retryingPartialItems}
                    className="text-xs font-semibold flex items-center gap-1.5"
                  >
                    {resettingPartialErp ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />}
                    Descartar Vínculo Parcial
                  </Button>
                </div>
              </div>
              {(erpSendError || insideSyncInfo.insideLastError) && (
                <p className="whitespace-pre-line leading-relaxed pl-6 opacity-90">
                  {erpSendError || insideSyncInfo.insideLastError}
                </p>
              )}
              <p className="text-[11px] pl-6 opacity-80">
                A API do Inside criou o orçamento com <strong>Status = P (Fechado Aguardando Liberação)</strong>. Se você reabrir esse orçamento para <strong>Aberto (A)</strong> lá no Inside ERP, clique em <strong>Vincular Itens no Orçamento #{insideSyncInfo.insideOrcamentoId}</strong> para injetar os produtos e serviços sem duplicar o orçamento.
              </p>
            </div>
          )}

          {!isErpPartialSync && (erpSendError || (!isErpFullySynced && insideSyncInfo.insideLastError)) && (() => {
            const activeErrText = erpSendError || insideSyncInfo.insideLastError || '';
            const isCorrelationErr = activeErrText.toLowerCase().includes('correlação') || activeErrText.toLowerCase().includes('correlacionados');
            return (
              <div className="p-3.5 rounded-xl border border-rose-500/40 bg-rose-500/10 text-xs text-rose-800 dark:text-rose-300 space-y-1">
                <div className="flex items-center gap-2 font-bold">
                  <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
                  {isCorrelationErr ? 'Envio Bloqueado — Pendência de Correlação' : 'Retorno de Validação do Inside ERP'}
                </div>
                <p className="whitespace-pre-line leading-relaxed pl-6">
                  {activeErrText}
                </p>
                {isCorrelationErr && (
                  <p className="text-[11px] opacity-80 pl-6 pt-0.5">
                    Acesse <strong>Empresas → Integração Inside ERP → Correlação Obrigatória</strong> para vincular 100% dos Produtos (`codProduto`) e Serviços/Recorrência (`codServico`) ativos e em operação.
                  </p>
                )}
              </div>
            );
          })()}

          {erpPrecheck && (
            <div className={`p-4 rounded-xl border text-xs space-y-3 ${erpPrecheck.ready ? 'border-emerald-500/40 bg-emerald-500/10' : 'border-amber-500/40 bg-amber-500/10'}`}>
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 font-bold text-sm text-text-primary">
                  {erpPrecheck.ready ? <CheckCircle2 className="w-4 h-4 text-emerald-600" /> : <AlertTriangle className="w-4 h-4 text-amber-600" />}
                  Pré-validação do Envio ao Inside ERP — {erpPrecheck.ready ? 'Tudo certo para enviar' : `${erpPrecheck.issues.length} pendência(s)`}
                </div>
                <button type="button" onClick={() => setErpPrecheck(null)} className="underline font-semibold text-text-muted">Fechar</button>
              </div>

              {erpPrecheck.totals && (
                <p className="text-text-muted">
                  {erpPrecheck.totals.produtos} produto(s) • {erpPrecheck.totals.servicos} serviço(s) único(s) • {erpPrecheck.totals.recorrencias || 0} recorrência(s) mensal(is) • Venda única R$ {erpPrecheck.totals.valor_venda_unica.toLocaleString('pt-BR', { minimumFractionDigits: 2 })} • Mensalidade R$ {erpPrecheck.totals.valor_mensal_recorrencia.toLocaleString('pt-BR', { minimumFractionDigits: 2 })}/mês <em>(valores não são alterados por esta correção)</em>
                </p>
              )}

              {erpPrecheck.ready && showEditCodesInPrecheck && (
                <div className="p-3 rounded-lg bg-bg-surface border border-border-subtle space-y-2.5">
                  <p className="font-bold text-text-primary">Ajustar Códigos Operacionais (sem alterar valores)</p>
                  <div className="flex flex-wrap items-center gap-3">
                    <label className="font-semibold">Cód. Vendedor ({erpPrecheck.vendedor?.name}):</label>
                    <input
                      type="number"
                      min={1}
                      value={fixVendedorCode}
                      onChange={(e) => setFixVendedorCode(e.target.value)}
                      placeholder={String(erpPrecheck.vendedor?.codigo_service || 'Ex: 965')}
                      className="w-28 px-2 py-1.5 rounded-md border border-border-strong bg-bg-surface font-mono"
                    />
                    <label className="font-semibold ml-2">Forma Pagto ({erpPrecheck.forma_pagamento?.descricao}):</label>
                    <select
                      value={fixFormaPagamentoCode}
                      onChange={(e) => setFixFormaPagamentoCode(e.target.value)}
                      className="min-w-[230px] px-2 py-1.5 rounded-md border border-border-strong bg-bg-surface"
                    >
                      <option value="">Manter #{erpPrecheck.forma_pagamento?.codigo_service}</option>
                      {(erpPrecheck.inside_formas_pagamento || []).map((f) => (
                        <option key={f.codigo} value={f.codigo}>#{f.codigo} — {f.descricao}</option>
                      ))}
                    </select>
                  </div>
                </div>
              )}

              {erpPrecheck.issues.map((issue, idx) => (
                <div key={`${issue.code}-${idx}`} className="p-3 rounded-lg bg-bg-surface border border-border-subtle space-y-2">
                  <p className="font-bold text-text-primary">{issue.title}</p>
                  <p className="text-text-muted">{issue.message}</p>

                  {issue.fix_type === 'VENDEDOR_CODE' && (
                    <div className="flex flex-wrap items-center gap-2">
                      <label className="font-semibold">Código do vendedor no Inside:</label>
                      <input
                        type="number"
                        min={1}
                        value={fixVendedorCode}
                        onChange={(e) => setFixVendedorCode(e.target.value)}
                        placeholder="Ex: 3724"
                        className="w-32 px-2 py-1.5 rounded-md border border-border-strong bg-bg-surface font-mono"
                      />
                      <span className="text-text-muted">Vincula '{erpPrecheck.vendedor?.name}' ao código do Inside (consulte no Inside: cadastro de vendedores).</span>
                    </div>
                  )}

                  {issue.fix_type === 'FORMA_PAGAMENTO_CODE' && (
                    <div className="flex flex-wrap items-center gap-2">
                      <label className="font-semibold">Forma de pagamento equivalente no Inside:</label>
                      <select
                        value={fixFormaPagamentoCode}
                        onChange={(e) => setFixFormaPagamentoCode(e.target.value)}
                        className="min-w-[260px] px-2 py-1.5 rounded-md border border-border-strong bg-bg-surface"
                      >
                        <option value="">Selecione...</option>
                        {(erpPrecheck.inside_formas_pagamento || []).map((f) => (
                          <option key={f.codigo} value={f.codigo}>#{f.codigo} — {f.descricao}</option>
                        ))}
                      </select>
                      <span className="text-text-muted">Apenas associa o código; as parcelas e valores da venda permanecem iguais.</span>
                    </div>
                  )}

                  {issue.fix_type === 'CORRELATION_PANEL' && (
                    <p className="text-text-muted">Correção em <strong>Empresas → Integração Inside ERP → Correlação Obrigatória</strong> (não altera valores da venda).</p>
                  )}
                </div>
              ))}

              <div className="flex flex-wrap items-center justify-end gap-2">
                {erpPrecheck.ready && (
                  <Button
                    type="button"
                    variant="outline"
                    onClick={() => setShowEditCodesInPrecheck(v => !v)}
                    className="text-xs"
                  >
                    {showEditCodesInPrecheck ? 'Ocultar Edição de Códigos' : 'Ajustar Cód. Vendedor / Forma Pagto'}
                  </Button>
                )}
                <Button type="button" variant="outline" onClick={runErpPrecheck} disabled={precheckLoading} className="text-xs flex items-center gap-1.5">
                  {precheckLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RefreshCw className="w-3.5 h-3.5" />} Revalidar
                </Button>
                {(showEditCodesInPrecheck || erpPrecheck.issues.some((i) => i.fix_type === 'VENDEDOR_CODE' || i.fix_type === 'FORMA_PAGAMENTO_CODE')) && (
                  <Button type="button" onClick={handleSavePrecheckFix} disabled={precheckSaving} className="text-xs bg-amber-600 hover:bg-amber-700 text-white font-bold flex items-center gap-1.5">
                    {precheckSaving ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />} Salvar correções
                  </Button>
                )}
              </div>
            </div>
          )}

          {/* Parecer da Análise Documental (Somente Leitura na Venda Express) */}
          {onboardingLink?.status === 'PREENCHIDO_AGUARDANDO_APROVACAO' && (
            <div className="p-3.5 rounded-xl border border-teal-500/30 bg-teal-500/10 text-xs text-teal-800 dark:text-teal-300 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Clock className="w-4 h-4 text-teal-600 shrink-0" />
                <span>
                  <strong>Em análise pelo setor de Cadastro:</strong> A confirmação ou recusa da Ficha Cadastral é realizada exclusivamente na tela de <strong>Análise de Cliente</strong>.
                </span>
              </div>
              {user?.is_analista_cadastro && budgetIdParam && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => navigate(`/comercial/analise-clientes?budgetId=${budgetIdParam}`)}
                  className="text-xs font-bold border-teal-500/40 text-teal-700 dark:text-teal-300"
                >
                  Ir para Análise de Cliente →
                </Button>
              )}
            </div>
          )}

          {onboardingLink?.status === 'APROVADO' && onboardingLink?.approved_by_name && (
            <div className="p-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 text-xs text-emerald-800 dark:text-emerald-300 flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              <div>
                <span>
                  Ficha Cadastral conferida e aprovada por <strong>{onboardingLink.approved_by_name}</strong>
                  {onboardingLink.approved_at ? ` em ${new Date(onboardingLink.approved_at).toLocaleString('pt-BR')}` : ''}.
                </span>
                {onboardingLink.review_notes && (
                  <p className="mt-0.5 opacity-90">Observação: {onboardingLink.review_notes}</p>
                )}
              </div>
            </div>
          )}

          {onboardingLink?.status === 'REJEITADO' && (
            <div className="p-3.5 rounded-xl border border-rose-500/40 bg-rose-500/10 text-xs text-rose-800 dark:text-rose-300 space-y-1">
              <div className="flex items-center gap-2 font-bold">
                <XCircle className="w-4 h-4 text-rose-600 shrink-0" />
                Ficha Cadastral Recusada na Análise Documental
                {onboardingLink.rejected_by_name ? ` por ${onboardingLink.rejected_by_name}` : ''}
                {onboardingLink.rejected_at ? ` (${new Date(onboardingLink.rejected_at).toLocaleString('pt-BR')})` : ''}
              </div>
              {onboardingLink.rejection_reason && (
                <p className="pl-6 font-medium">
                  <strong>Motivo:</strong> {onboardingLink.rejection_reason}
                </p>
              )}
              <p className="pl-6 text-[11px] opacity-85">
                O link externo permanece liberado para que o cliente ajuste os dados ou anexe os documentos solicitados.
              </p>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-end gap-2 pt-3 border-t border-border-subtle">
            {!isErpFullySynced && (budgetStatus === 'GANHO') && (
              <Button type="button" variant="outline" onClick={runErpPrecheck} disabled={precheckLoading} className="text-xs flex items-center gap-1.5">
                {precheckLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <ShieldCheck className="w-3.5 h-3.5" />} Pré-validar ERP
              </Button>
            )}
            {onboardingLink?.submitted_data && (
              <Button type="button" variant="outline" onClick={() => setIsFichaDataModalOpen(true)} className="text-xs flex items-center gap-1.5">
                <Eye className="w-3.5 h-3.5" /> Ver Dados Preenchidos
              </Button>
            )}
            <Button
              type="button"
              onClick={handleSendToErp}
              disabled={!canSendToErp || sendingErp || precheckLoading}
              className={`text-xs font-bold flex items-center gap-1.5 ${canSendToErp ? 'bg-emerald-700 hover:bg-emerald-800 text-white' : 'opacity-50 cursor-not-allowed'}`}
              title={
                isErpFullySynced
                  ? `Já enviado ao Inside ERP (Orçamento #${insideSyncInfo.insideOrcamentoId})`
                  : isErpPartialSync
                  ? 'Descarte primeiro o envio parcial acima antes de reenviar'
                  : canSendToErp
                  ? 'Pré-validar e Enviar ao Inside ERP (Empresa 1 — Stelmat)'
                  : 'Disponível após proposta aprovada e Ficha Cadastral preenchida e aprovada'
              }
            >
              {sendingErp || precheckLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
              {budgetStatus === 'ENVIADO_ERP' || isErpFullySynced
                ? `Enviado ao ERP${insideSyncInfo.insideOrcamentoId ? ` (#${insideSyncInfo.insideOrcamentoId})` : ''}`
                : 'Enviar ao ERP'}
            </Button>
          </div>
        </div>
      )}

      {/* Banner de Bloqueio por Fator abaixo do Limite */}
      {isPendingApproval && (
        <div className="p-4 bg-amber-500/10 border-2 border-amber-500/30 rounded-2xl flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="p-2.5 bg-amber-500 text-white rounded-xl shadow-md shrink-0">
              <Lock className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-bold text-amber-800 dark:text-amber-300 text-base flex items-center gap-2">
                Autorização da Gerência Necessária
              </h3>
              <p className="text-sm text-amber-700 dark:text-amber-400 mt-0.5">
                Um ou mais kits selecionados possuem fator abaixo da margem mínima permitida para o vendedor.
                A emissão de propostas comerciais e a finalização da venda estão bloqueadas até a aprovação por senha de um Gerente ou Administrador.
              </p>
            </div>
          </div>
          <Button
            onClick={handleOpenAuthModal}
            className="bg-amber-600 hover:bg-amber-700 text-white font-bold px-4 py-2.5 rounded-xl shadow-md flex items-center gap-2 whitespace-nowrap shrink-0"
          >
            <KeyRound className="w-4 h-4" />
            Autorizar Venda (Gerente/Admin)
          </Button>
        </div>
      )}

      {/* Abas Principais: Lançamento vs DRV da Venda */}
      {canViewDrv && (
        <div className="flex flex-wrap items-center justify-between gap-3 bg-bg-card border border-border-subtle rounded-2xl p-2 shadow-sm">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setActiveViewTab('VENDA_FORM')}
              className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold transition-all ${
                activeViewTab === 'VENDA_FORM'
                  ? 'bg-brand-primary text-white shadow-sm'
                  : 'text-text-muted hover:text-text-primary hover:bg-bg-subtle'
              }`}
            >
              <ShoppingCart className="w-4 h-4" />
              <span>Lançamento &amp; Precificação</span>
            </button>

            <button
              type="button"
              disabled={!budgetIdParam}
              onClick={() => budgetIdParam && setActiveViewTab('DRV')}
              className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold transition-all ${
                !budgetIdParam
                  ? 'opacity-50 cursor-not-allowed text-text-muted'
                  : activeViewTab === 'DRV'
                  ? 'bg-emerald-600 text-white shadow-sm'
                  : 'text-text-muted hover:text-emerald-700 dark:hover:text-emerald-400 hover:bg-emerald-500/10'
              }`}
              title={!budgetIdParam ? 'Salve a Venda Express primeiro para gerar o DRV' : 'Demonstrativo de Resultado de Venda (DRV)'}
            >
              <TrendingUp className="w-4 h-4" />
              <span>DRV da Venda</span>
              {dreData && (
                <span
                  className={`px-2 py-0.5 rounded-full text-xs font-mono font-bold ${
                    activeViewTab === 'DRV'
                      ? 'bg-white/20 text-white'
                      : Number(dreData.margem_liquida) >= 0
                      ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                      : 'bg-rose-500/15 text-rose-700 dark:text-rose-300'
                  }`}
                >
                  {Number(dreData.margem_liquida || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}%
                </span>
              )}
            </button>
          </div>

          {!budgetIdParam && (
            <span className="text-xs text-text-muted pr-3">
              Salve a venda para liberar o cálculo completo e exportação PDF do DRV.
            </span>
          )}
        </div>
      )}

      {activeViewTab === 'DRV' && budgetIdParam && canViewDrv ? (
        <ExpressDrvPanel
          dreData={dreData}
          loadingDre={loadingDre}
          downloadingPdf={downloadingDrePdf}
          hasUnsavedChanges={hasUnsavedDrvChanges}
          onRefresh={() => loadExpressDre(budgetIdParam)}
          onDownloadPdf={handleDownloadExpressDrePdf}
        />
      ) : (
        <>
      {/* 1. Header Card: Cliente, Equipe, Vendedor */}
      <div className="bg-bg-card border border-border-subtle rounded-2xl p-6 shadow-sm space-y-5">
        <h2 className="text-base font-bold text-text-primary flex items-center gap-2 border-b border-border-subtle pb-3">
          <Building2 className="w-4 h-4 text-brand-primary" />
          Identificação da Venda & Equipe
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
          {/* Customer Selection */}
          <div className="space-y-1.5 relative">
            <div className="flex justify-between items-center">
              <label className="text-sm font-semibold text-text-primary">Cliente (Nome ou Razão Social) *</label>
              {!isFinalized && (
                <button
                  type="button"
                  onClick={() => {
                    setPendingWinAfterCustomerCreate(false);
                    setIsCustomerModalOpen(true);
                  }}
                  className="text-xs font-semibold text-brand-primary hover:underline flex items-center gap-1"
                >
                  <Plus className="w-3.5 h-3.5" />
                  {customerId ? 'Novo Cliente' : 'Cadastrar CPF/CNPJ'}
                </button>
              )}
            </div>
            <Input
              type="text"
              placeholder={isFinalized ? '' : 'Digite apenas o nome do cliente ou busque por CNPJ...'}
              value={customerSearch}
              disabled={isFinalized}
              onChange={(e) => searchCustomers(e.target.value)}
              className="w-full text-sm"
            />
            {customerId ? (
              <p className="text-[11px] text-emerald-600 dark:text-emerald-400 font-medium flex items-center gap-1">
                <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
                <span>Cliente cadastrado vinculado{customerCnpj ? ` (${customerCnpj})` : ''}</span>
              </p>
            ) : customerSearch.trim() ? (
              <p className="text-[11px] text-amber-600 dark:text-amber-400 font-medium flex items-center gap-1">
                <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
                <span>Apenas nome informado — o CPF/CNPJ será solicitado ao concluir a venda como Ganha.</span>
              </p>
            ) : null}
            {customersList.length > 0 && !isFinalized && (
              <div className="absolute top-full left-0 right-0 mt-1 bg-bg-surface border border-border-subtle rounded-xl shadow-xl z-50 max-h-56 overflow-y-auto">
                {customersList.map(c => (
                  <div
                    key={c.id}
                    onClick={() => {
                      setCustomerId(c.id);
                      setCustomerCnpj(c.cnpj || '');
                      setCustomerSearch(c.razao_social || c.nome_fantasia || '');
                      setCustomersList([]);
                    }}
                    className="p-3 hover:bg-bg-subtle cursor-pointer border-b border-border-subtle last:border-0 text-sm"
                  >
                    <p className="font-semibold text-text-primary">{c.razao_social}</p>
                    <p className="text-xs text-text-muted">{c.cnpj || c.nome_fantasia}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Sales Team Fixed / Locked */}
          <div className="space-y-1.5">
            <label className="text-sm font-semibold text-text-primary flex items-center justify-between">
              <span>Equipe de Vendas</span>
              <span className="text-[10px] font-bold uppercase tracking-wider text-amber-500 bg-amber-500/10 px-2 py-0.5 rounded border border-amber-500/20 flex items-center gap-1">
                <Zap className="w-3 h-3 text-amber-500" /> Venda Express
              </span>
            </label>
            <div className="w-full px-3.5 py-2.5 border border-border-subtle rounded-lg bg-bg-deep text-text-primary text-sm font-semibold flex items-center justify-between h-10 shadow-inner">
              <span className="truncate">{selectedTeam ? selectedTeam.nome : 'Equipe Venda Express'}</span>
              {selectedTeam?.nomenclatura_orcamento && (
                <span className="text-xs font-mono text-text-muted shrink-0">
                  {selectedTeam.nomenclatura_orcamento}
                </span>
              )}
            </div>
          </div>

          {/* Vendedor */}
          <div className="space-y-1.5">
            <label className="text-sm font-semibold text-text-primary">Consultor / Vendedor</label>
            <select
              value={vendedorId}
              disabled={isFinalized}
              onChange={(e) => setVendedorId(e.target.value)}
              className="w-full px-3.5 py-2.5 border border-border rounded-lg bg-bg-surface text-text-primary text-sm focus:ring-2 focus:ring-brand-primary/20 focus:border-brand-primary outline-none disabled:opacity-60 disabled:cursor-not-allowed"
            >
              {filteredVendedores.map(v => (
                <option key={v.id} value={v.id}>
                  {v.name}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* 2. Items & Kits Grid with Distinct Tabs */}
      <div className="bg-bg-card border border-border-subtle rounded-2xl p-6 shadow-sm space-y-6">
        {/* Section Header */}
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 border-b border-border-subtle pb-4">
          <div>
            <h2 className="text-base font-bold text-text-primary flex items-center gap-2">
              <Package className="w-4 h-4 text-brand-primary" />
              Lançamento de Kits & Precificação
            </h2>
            <p className="text-xs text-text-muted mt-0.5">
              Alterne entre as abas para lançar <strong>Kits de Venda</strong> e <strong>Recorrência Mensal (Locação/Comodato)</strong> com cálculo automático.
            </p>
          </div>

          {!isFinalized && (
            <div className="flex flex-wrap items-center gap-2">
              {items.length > 0 && (
                <Button
                  type="button"
                  onClick={handleRefreshStockAndCosts}
                  disabled={refreshingStockAndCosts || saving}
                  variant="outline"
                  className="flex items-center gap-2 text-sm border-emerald-500/30 bg-emerald-500/5 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-500/15 font-semibold"
                  title="Recalcula os custos e preços dos kits com base nos Orçamentos de Compra e Estoque ERP mais recentes"
                >
                  <RefreshCw className={`w-4 h-4 ${refreshingStockAndCosts ? 'animate-spin' : ''}`} />
                  {refreshingStockAndCosts ? 'Atualizando...' : 'Revalidar Estoque & Custos'}
                </Button>
              )}
              <Button
                type="button"
                onClick={() => handleOpenKitModal(activeKitTab)}
                variant="outline"
                className="flex items-center gap-2 text-sm border-border-subtle text-text-primary hover:bg-bg-subtle font-semibold"
              >
                <Search className="w-4 h-4 text-brand-primary" />
                Selecionar Kit Pronto
              </Button>
              <Button
                type="button"
                onClick={() => handleOpenCreateKitModal(activeKitTab)}
                variant="primary"
                className="flex items-center gap-2 text-sm bg-brand-primary hover:bg-brand-primary/90 text-white font-semibold shadow-sm"
              >
                <Plus className="w-4 h-4" />
                {activeKitTab === 'VENDA' ? 'Criar Kit de Venda' : 'Criar Kit de Recorrência'}
              </Button>
            </div>
          )}
        </div>

        {/* Tab Buttons Navigation */}
        <div className="flex items-center gap-2 border-b border-border-subtle pb-2">
          <button
            type="button"
            onClick={() => setActiveKitTab('VENDA')}
            className={`flex items-center gap-2.5 px-4 py-2.5 rounded-xl font-bold text-sm transition-all ${
              activeKitTab === 'VENDA'
                ? 'bg-brand-primary/10 text-brand-primary border border-brand-primary/20 shadow-sm'
                : 'text-text-muted hover:text-text-primary hover:bg-bg-subtle/50'
            }`}
          >
            <ShoppingCart className="w-4 h-4" />
            <span>Kits de Venda</span>
            <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
              activeKitTab === 'VENDA' 
                ? 'bg-brand-primary text-white' 
                : 'bg-bg-deep text-text-muted border border-border-subtle'
            }`}>
              {vendaItems.length}
            </span>
            {totalVenda > 0 && (
              <span className="text-xs font-mono font-semibold ml-1">
                ({formatCurrency(totalVenda)})
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={() => setActiveKitTab('RECORRENCIA')}
            className={`flex items-center gap-2.5 px-4 py-2.5 rounded-xl font-bold text-sm transition-all ${
              activeKitTab === 'RECORRENCIA'
                ? 'bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 border border-indigo-500/20 shadow-sm'
                : 'text-text-muted hover:text-text-primary hover:bg-bg-subtle/50'
            }`}
          >
            <Repeat className="w-4 h-4" />
            <span>Recorrência Mensal</span>
            <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
              activeKitTab === 'RECORRENCIA' 
                ? 'bg-indigo-600 text-white' 
                : 'bg-bg-deep text-text-muted border border-border-subtle'
            }`}>
              {recorrenciaItems.length}
            </span>
            {totalRecorrencia > 0 && (
              <span className="text-xs font-mono font-semibold ml-1">
                ({formatCurrency(totalRecorrencia)}/mês)
              </span>
            )}
          </button>
        </div>

        {/* Tab Content */}
        {currentTabItems.length === 0 ? (
          <div className="border border-dashed border-border-subtle rounded-xl p-10 text-center text-text-muted space-y-3">
            {activeKitTab === 'VENDA' ? (
              <>
                <ShoppingCart className="w-12 h-12 mx-auto text-text-muted/40" />
                <p className="font-semibold text-text-primary">Nenhum kit de venda adicionado.</p>
                <p className="text-sm">Selecione um kit pronto do catálogo ou crie um kit exclusivo para esta venda.</p>
                {!isFinalized && (
                  <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
                    <Button
                      type="button"
                      onClick={() => handleOpenKitModal('VENDA')}
                      variant="outline"
                      className="text-xs border-border-subtle text-text-primary font-semibold"
                    >
                      <Search className="w-3.5 h-3.5 mr-1.5 text-brand-primary" />
                      Selecionar Kit Pronto
                    </Button>
                    <Button
                      type="button"
                      onClick={() => handleOpenCreateKitModal('VENDA')}
                      variant="primary"
                      className="text-xs bg-brand-primary text-white font-semibold"
                    >
                      <Plus className="w-3.5 h-3.5 mr-1.5" />
                      Criar Kit de Venda
                    </Button>
                  </div>
                )}
              </>
            ) : (
              <>
                <Repeat className="w-12 h-12 mx-auto text-text-muted/40" />
                <p className="font-semibold text-text-primary">Nenhum kit de recorrência mensal adicionado.</p>
                <p className="text-sm">Selecione um kit pronto de locação/comodato ou crie um kit exclusivo para esta venda.</p>
                {!isFinalized && (
                  <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
                    <Button
                      type="button"
                      onClick={() => handleOpenKitModal('RECORRENCIA')}
                      variant="outline"
                      className="text-xs border-border-subtle text-text-primary font-semibold"
                    >
                      <Search className="w-3.5 h-3.5 mr-1.5 text-brand-primary" />
                      Selecionar Kit Pronto
                    </Button>
                    <Button
                      type="button"
                      onClick={() => handleOpenCreateKitModal('RECORRENCIA')}
                      variant="primary"
                      className="text-xs bg-brand-primary text-white font-semibold"
                    >
                      <Plus className="w-3.5 h-3.5 mr-1.5" />
                      Criar Kit de Recorrência
                    </Button>
                  </div>
                )}
              </>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            {currentTabItems.map((item) => {
              const origIdx = item.originalIndex;
              const isRec = isRecorrencia(item.tipo_contrato);

              return (
                <div 
                  key={`${item.opportunity_kit_id}_${origIdx}`}
                  className={`p-5 rounded-xl border transition-all ${
                    item.requer_aprovacao 
                      ? 'border-amber-500/40 bg-amber-500/5' 
                      : 'border-border-subtle bg-bg-surface hover:border-brand-primary/40'
                  }`}
                >
                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-center">
                    {/* 1. Kit Title & Base List Price */}
                    <div className="lg:col-span-4 space-y-1 min-w-0 pr-2">
                      <div className="flex items-center gap-2">
                        <h4 className="font-bold text-base text-text-primary truncate" title={item.nome_kit}>
                          {item.nome_kit}
                        </h4>
                      </div>

                      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-text-muted">
                        <span>{isRec ? 'Mensalidade Tabela' : 'Preço Tabela'}: <strong className="text-text-primary font-semibold">{formatCurrency(item.valor_unitario_base)}</strong></span>
                        {isRec && Number(item.valor_instalacao || 0) > 0 && (
                          <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-700 dark:text-amber-300 border border-amber-500/20 font-medium text-[11px]">
                            Instalação: <strong>{formatCurrency(Number(item.valor_instalacao || 0))}</strong>
                            <span className="opacity-80">
                              ({item.instalacao_inclusa ? 'Embutida na mensalidade' : 'Cobrada à parte'})
                            </span>
                          </span>
                        )}
                        {!isRec && Number(item.valor_produtos || 0) > 0 && Number(item.valor_servicos_instalacao || 0) > 0 && (
                          <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-sky-500/10 text-sky-700 dark:text-sky-300 border border-sky-500/20 font-medium text-[11px]">
                            Produtos: <strong>{formatCurrency(Number(item.valor_produtos || 0))}</strong> • Serviço de Instalação: <strong>{formatCurrency(Number(item.valor_servicos_instalacao || 0))}</strong>
                          </span>
                        )}
                      </div>
                    </div>

                    {/* 2. Pricing Inputs: Qtd, Valor Final, Desconto %, Acrescimo % */}
                    <div className="lg:col-span-5 grid grid-cols-4 gap-2.5 items-end">
                      <div>
                        <label className="block text-[11px] font-bold text-text-muted uppercase mb-1 text-center truncate">Qtd</label>
                        <NumericValueInput
                          value={item.quantidade}
                          decimals={0}
                          min={1}
                          disabled={isFinalized}
                          placeholder="1"
                          onChange={(val) => recalculateItemPricing(origIdx, { quantidade: Math.max(1, Math.round(val)) })}
                          className="w-full text-center font-bold text-sm"
                        />
                      </div>

                      <div>
                        <label className="block text-[11px] font-bold text-text-muted uppercase mb-1 text-center truncate">
                          {isRec ? 'Valor Mensal' : 'Valor Final'}
                        </label>
                        <NumericValueInput
                          value={item.valor_unitario_final}
                          decimals={2}
                          min={0}
                          disabled={isFinalized}
                          placeholder="0.00"
                          onChange={(val) => recalculateItemPricing(origIdx, { valor_final: val })}
                          className="w-full text-center font-bold text-sm text-text-primary"
                        />
                      </div>

                      <div>
                        <label className="block text-[11px] font-bold text-emerald-600 uppercase mb-1 text-center truncate">
                          Desconto (%)
                        </label>
                        <NumericValueInput
                          value={item.desconto_percentual}
                          decimals={2}
                          min={0}
                          max={100}
                          disabled={isFinalized}
                          placeholder="0.00"
                          onChange={(val) => recalculateItemPricing(origIdx, { desconto_percentual: val, acrescimo_percentual: 0 })}
                          className="w-full text-center font-bold text-sm text-emerald-600 border-emerald-500/30"
                        />
                      </div>

                      <div>
                        <label className="block text-[11px] font-bold text-blue-600 uppercase mb-1 text-center truncate">
                          Acréscimo (%)
                        </label>
                        <NumericValueInput
                          value={item.acrescimo_percentual}
                          decimals={2}
                          min={0}
                          disabled={isFinalized}
                          placeholder="0.00"
                          onChange={(val) => recalculateItemPricing(origIdx, { acrescimo_percentual: val, desconto_percentual: 0 })}
                          className="w-full text-center font-bold text-sm text-blue-600 border-blue-500/30"
                        />
                      </div>
                    </div>

                    {/* 3. Financial Results, Despesas & Actions */}
                    <div className="lg:col-span-3 flex items-center justify-between lg:justify-end gap-3 min-w-0 pt-3 lg:pt-0 border-t lg:border-0 border-border-subtle">
                      <div className="space-y-1 text-right min-w-0">
                        <div className="flex items-center gap-1.5 justify-end flex-wrap">
                          {item.nome_politica && (
                            <span className="text-[10px] text-text-muted italic truncate max-w-[120px]" title={`Política: ${item.nome_politica}`}>
                              {item.nome_politica}
                            </span>
                          )}

                          <span className="text-xs font-mono bg-brand-primary/10 text-brand-primary px-2 py-0.5 rounded font-bold whitespace-nowrap">
                            Fator: {Number(item.fator_efetivo || 1).toFixed(4)}
                          </span>
                        </div>

                        <div className="flex items-center gap-1.5 justify-end">
                          {(() => {
                            const vComBruta = Number(item.valor_comissao_bruta ?? item.valor_comissao_estimada ?? 0);
                            const pComBruta = Number(item.comissao_bruta_percentual ?? item.comissao_percentual ?? 0);
                            const vDsr = Number(item.valor_dsr ?? 0);
                            const vFgts = Number(item.valor_fgts ?? 0);
                            const vInss = Number(item.valor_inss ?? 0);
                            const vDemais = Number(item.valor_demais ?? 0);
                            const vComLiq = Number(item.valor_comissao_liquida ?? (vComBruta - vDsr - vFgts - vInss - vDemais));
                            const vDespOp = Number(item.valor_despesa_operacional ?? 0);
                            const pDespOp = Number(item.despesa_operacional_percentual ?? 0);
                            const vDespVenda = Number(item.valor_despesas_venda ?? (vComLiq + vDespOp));
                            const pDespVenda = Number(item.despesas_venda_percentual ?? (item.valor_total_final ? (vDespVenda / item.valor_total_final) * 100 : 0));

                            return (
                              <Tooltip
                                variant="light"
                                content={
                                  <div className="p-2 space-y-1 text-xs font-mono min-w-[270px] text-text-secondary">
                                    {/* Top: Comissão Bruta */}
                                    <div className="flex justify-between items-center text-text-muted">
                                      <span>Comissão Bruta <span className="text-[11px] font-normal">({pComBruta.toFixed(2)}%)</span></span>
                                      <span className="font-semibold text-text-primary">{formatCurrency(vComBruta)}</span>
                                    </div>

                                    {/* Middle: Inner Box with Deductions and Net Commission */}
                                    <div className="bg-amber-500/10 dark:bg-amber-950/30 border border-amber-500/20 rounded-lg p-2.5 my-1.5 space-y-1 text-[11px]">
                                      <div className="flex justify-between items-center text-text-muted">
                                        <span>(-) DSR:</span>
                                        <span className="text-text-muted font-medium font-mono">{formatCurrency(vDsr)}</span>
                                      </div>
                                      <div className="flex justify-between items-center text-text-muted">
                                        <span>(-) FGTS:</span>
                                        <span className="text-text-muted font-medium font-mono">{formatCurrency(vFgts)}</span>
                                      </div>
                                      <div className="flex justify-between items-center text-text-muted">
                                        <span>(-) INSS:</span>
                                        <span className="text-text-muted font-medium font-mono">{formatCurrency(vInss)}</span>
                                      </div>
                                      <div className="flex justify-between items-center text-text-muted">
                                        <span>(-) Outros:</span>
                                        <span className="text-text-muted font-medium font-mono">{formatCurrency(vDemais)}</span>
                                      </div>
                                      <div className="border-t border-amber-500/30 pt-1.5 mt-1 flex justify-between items-center font-bold text-emerald-600 dark:text-emerald-400">
                                        <span>Comissão Líquida:</span>
                                        <span className="font-mono">{formatCurrency(vComLiq)}</span>
                                      </div>
                                    </div>

                                    {/* Bottom: Despesa Operacional */}
                                    <div className="flex justify-between items-center text-text-muted pt-0.5">
                                      <span>Desp. Operacional <span className="text-[11px] font-normal">({pDespOp.toFixed(2)}%)</span></span>
                                      <span className="font-semibold text-text-primary">{formatCurrency(vDespOp)}</span>
                                    </div>
                                  </div>
                                }
                              >
                                <span className="inline-flex items-center gap-1 text-xs font-bold text-indigo-700 dark:text-indigo-300 bg-indigo-500/10 hover:bg-indigo-500/20 px-2 py-0.5 rounded cursor-help border border-indigo-500/20 transition-colors whitespace-nowrap">
                                  Desp. de Venda: {formatCurrency(vDespVenda)} ({pDespVenda.toFixed(2)}%)
                                </span>
                              </Tooltip>
                            );
                          })()}
                        </div>

                        <div className="text-xs text-text-muted flex items-center gap-2 justify-end">
                          <span>Total: <strong className="text-text-primary text-sm font-bold">{formatCurrency(item.valor_total_final)}{isRec ? '/mês' : ''}</strong></span>
                        </div>
                      </div>

                      {/* Actions */}
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => setKitToEdit({ id: item.opportunity_kit_id, nome: item.nome_kit })}
                          className="p-2 text-brand-primary hover:bg-brand-primary/10 rounded-lg transition-colors cursor-pointer"
                          title={isFinalized ? "Visualizar composição do kit" : "Visualizar / Editar composição do kit"}
                        >
                          <Eye className="w-4 h-4" />
                        </button>

                        {!isFinalized && (
                          <button
                            type="button"
                            onClick={() => handleRemoveItem(origIdx)}
                            className="p-2 text-brand-danger hover:bg-brand-danger/10 rounded-lg transition-colors cursor-pointer"
                            title="Remover kit"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Approval Warning or Approved Notice */}
                  {item.requer_aprovacao && (
                    isApproved ? (
                      <div className="mt-3 pt-3 border-t border-emerald-500/20 flex items-center gap-2 text-xs font-semibold text-emerald-700 dark:text-emerald-400">
                        <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                        <span>Fator com margem especial — Aprovado pela Gerência {approverName ? `(${approverName})` : ''}</span>
                      </div>
                    ) : !isFinalized ? (
                      <div className="mt-3 pt-3 border-t border-amber-500/20 flex items-center gap-2 text-xs font-semibold text-amber-700 dark:text-amber-400">
                        <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600" />
                        <span>{item.motivo_aprovacao || 'Fator abaixo do limite mínimo. Esta venda exigirá aprovação da gerência comercial.'}</span>
                      </div>
                    ) : null
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* 3. Payment Method & Summary Footer */}
      <div className="bg-bg-card border border-border-subtle rounded-2xl p-6 shadow-sm space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8 items-start">
          {/* Payment Method & Notes */}
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-semibold text-text-primary mb-1.5 flex items-center gap-1.5">
                <CreditCard className="w-4 h-4 text-brand-primary" />
                Forma de Pagamento
              </label>
              <select
                value={formaPagamentoId}
                disabled={isFinalized}
                onChange={(e) => setFormaPagamentoId(e.target.value)}
                className="w-full px-3.5 py-2.5 border border-border rounded-lg bg-bg-surface text-text-primary text-sm font-medium focus:ring-2 focus:ring-brand-primary/20 focus:border-brand-primary outline-none disabled:opacity-60 disabled:cursor-not-allowed"
              >
                <option value="">Selecione a forma de pagamento...</option>
                {paymentMethods.map(p => (
                  <option key={p.id} value={p.id}>{p.nome}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-semibold text-text-primary mb-1.5">
                Observações do Pedido / Proposta
              </label>
              <textarea
                rows={3}
                value={observacoes}
                disabled={isFinalized}
                onChange={(e) => setObservacoes(e.target.value)}
                placeholder="Condições especiais, entrega, observações de faturamento..."
                className="w-full px-3.5 py-2.5 border border-border rounded-lg bg-bg-surface text-text-primary text-sm focus:ring-2 focus:ring-brand-primary/20 focus:border-brand-primary outline-none resize-none disabled:opacity-60 disabled:cursor-not-allowed"
              />
            </div>
          </div>

          {/* Financial Summary Card */}
          <div className="p-6 rounded-2xl bg-bg-surface border border-border-subtle space-y-4">
            <h3 className="text-sm font-bold text-text-muted uppercase tracking-wider">
              Resumo Financeiro da Venda
            </h3>

            <div className="space-y-2.5 text-sm border-b border-border-subtle pb-4">
              {totalProdutosVenda > 0 && (
                <div className="flex justify-between text-text-muted">
                  <span>Subtotal Produtos (Venda):</span>
                  <span className="font-semibold text-text-primary">{formatCurrency(totalProdutosVenda)}</span>
                </div>
              )}
              {totalInstalacaoSeparada > 0 && (
                <div className="flex justify-between text-text-muted">
                  <span>Subtotal Serviço de Instalação:</span>
                  <span className="font-semibold text-amber-600 dark:text-amber-400">{formatCurrency(totalInstalacaoSeparada)}</span>
                </div>
              )}
              {totalInstalacaoEmbutida > 0 && (
                <div className="flex justify-between text-text-muted">
                  <span>Instalação (Embutida na Recorrência):</span>
                  <span className="font-semibold text-amber-600 dark:text-amber-400">{formatCurrency(totalInstalacaoEmbutida)}</span>
                </div>
              )}
              {totalProdutosVenda === 0 && totalInstalacaoSeparada === 0 && (
                <div className="flex justify-between text-text-muted">
                  <span>Subtotal Venda (Kits):</span>
                  <span className="font-semibold text-text-primary">{formatCurrency(totalVenda)}</span>
                </div>
              )}
              <div className="flex justify-between text-text-muted">
                <span>Subtotal Recorrência Mensal:</span>
                <span className="font-semibold text-indigo-600 dark:text-indigo-400">{formatCurrency(totalRecorrencia)}/mês</span>
              </div>
              <div className="flex justify-between text-text-muted">
                <span>Quantidade Total de Kits:</span>
                <span className="font-semibold text-text-primary">{totalQtdVenda} Venda | {totalQtdRecorrencia} Recorrência</span>
              </div>
              <div className="flex justify-between items-center text-text-muted">
                <span>Desp. de Venda Total:</span>
                <Tooltip
                  variant="light"
                  content={
                    <div className="p-2 space-y-1.5 text-xs font-mono min-w-[280px]">
                      <p className="font-bold text-[11px] uppercase tracking-wider text-text-muted border-b border-border-subtle pb-1 mb-1">
                        Despesas de Venda por Kit
                      </p>
                      {items.map((it, i) => {
                        const vComBruta = Number(it.valor_comissao_bruta ?? it.valor_comissao_estimada ?? 0);
                        const vDsr = Number(it.valor_dsr ?? 0);
                        const vFgts = Number(it.valor_fgts ?? 0);
                        const vInss = Number(it.valor_inss ?? 0);
                        const vDemais = Number(it.valor_demais ?? 0);
                        const vComLiq = Number(it.valor_comissao_liquida ?? (vComBruta - vDsr - vFgts - vInss - vDemais));
                        const vDespOp = Number(it.valor_despesa_operacional ?? 0);
                        const vDesp = Number(it.valor_despesas_venda ?? (vComLiq + vDespOp));
                        return (
                          <div key={i} className="flex justify-between items-center text-text-secondary gap-3 py-0.5">
                            <span className="truncate max-w-[200px] text-text-muted">{it.nome_kit || `Kit ${i + 1}`}</span>
                            <span className="font-bold text-text-primary shrink-0">{formatCurrency(vDesp)}</span>
                          </div>
                        );
                      })}
                      <div className="border-t border-border-subtle pt-1 mt-1 flex justify-between items-center font-bold text-indigo-600 dark:text-indigo-400">
                        <span>Total Geral:</span>
                        <span>{formatCurrency(totalDespesasVenda)}</span>
                      </div>
                    </div>
                  }
                >
                  <span className="font-semibold text-indigo-600 dark:text-indigo-400 cursor-help border-b border-dashed border-indigo-400">
                    {formatCurrency(totalDespesasVenda)}
                  </span>
                </Tooltip>
              </div>
              <div className="flex justify-between items-center font-semibold text-xs pt-1">
                <span className="text-text-secondary">Alçada Comercial:</span>
                {isApproved ? (
                  <span className="text-emerald-600 dark:text-emerald-400 font-bold flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Aprovado pela Gerência {approverName ? `(${approverName})` : ''}
                  </span>
                ) : hasPendingApproval ? (
                  <span className="text-amber-600 dark:text-amber-400 font-bold flex items-center gap-1">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    Requer Aprovação
                  </span>
                ) : (
                  <span className="text-emerald-600 dark:text-emerald-400 font-bold flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    Dentro da Alçada
                  </span>
                )}
              </div>
            </div>

            <div className="flex justify-between items-center pt-1">
              <div className="space-y-1">
                {totalVenda > 0 && (
                  <div>
                    <p className="text-[11px] text-text-muted uppercase font-bold">Total Venda</p>
                    <p className="text-xl font-extrabold text-brand-primary">{formatCurrency(totalVenda)}</p>
                  </div>
                )}
                {totalRecorrencia > 0 && (
                  <div>
                    <p className="text-[11px] text-text-muted uppercase font-bold">Recorrência Mensal</p>
                    <p className="text-xl font-extrabold text-indigo-600 dark:text-indigo-400">{formatCurrency(totalRecorrencia)}<span className="text-xs text-text-muted font-normal">/mês</span></p>
                  </div>
                )}
                {totalVenda === 0 && totalRecorrencia === 0 && (
                  <div>
                    <p className="text-xs text-text-muted uppercase font-bold">Valor Total da Proposta</p>
                    <p className="text-2xl font-extrabold text-brand-primary">R$ 0,00</p>
                  </div>
                )}
              </div>

              {!isFinalized && (
                <Button
                  onClick={handleSaveExpressSale}
                  disabled={saving || items.length === 0}
                  className="bg-brand-primary hover:bg-brand-primary/90 text-white font-bold px-6 py-3 rounded-xl shadow-lg hover:shadow-brand-primary/20 transition-all text-sm"
                >
                  {saving ? 'Gravando...' : 'Salvar Venda Express'}
                </Button>
              )}
            </div>
          </div>
        </div>
      </div>
        </>
      )}

      {/* Modals */}
      <OpportunityKitSearchModal
        isOpen={kitModalConfig.isOpen}
        onClose={() => setKitModalConfig(prev => ({ ...prev, isOpen: false }))}
        onSelect={handleAddKitFromModal}
        onCreateNew={() => handleOpenCreateKitModal(activeKitTab)}
        title={kitModalConfig.title}
        allowedTypes={kitModalConfig.allowedTypes}
        salesTeamId={salesTeamId}
      />

      {/* Create New Kit Modal */}
      {showCreateKitModal && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-2 sm:p-4 bg-black/50 backdrop-blur-sm animate-in fade-in duration-200">
          <div className="bg-bg-deep rounded-2xl shadow-2xl w-full h-full max-w-[98vw] max-h-[98vh] flex flex-col overflow-hidden">
            <div className="p-4 border-b border-border-subtle bg-bg-surface flex justify-between items-center shrink-0">
              <h3 className="font-semibold text-lg text-text-primary flex items-center gap-2">
                <Plus className="w-5 h-5 text-brand-primary" />
                Criar Kit Específico para a Venda Express
              </h3>
              <button 
                onClick={() => setShowCreateKitModal(false)} 
                className="p-1.5 hover:bg-black/5 dark:hover:bg-white/5 rounded-lg transition-colors text-text-muted hover:text-text-primary"
                title="Fechar"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 sm:p-6 bg-bg-deep">
              <OpportunityKitForm
                isModal={true}
                isExpressExclusive={true}
                initialSalesBudgetId={budgetIdParam}
                initialSalesTeamId={salesTeamId}
                initialSalesTeamNome={selectedTeam?.nome}
                initialTipoContrato={createKitTipoContrato}
                onClose={() => setShowCreateKitModal(false)}
                onSuccess={(savedKit) => {
                  setShowCreateKitModal(false);
                  if (savedKit) {
                    handleAddKitFromModal(savedKit);
                  }
                }}
              />
            </div>
          </div>
        </div>
      )}

      {/* Modal de Junção / Agrupamento Customizado de Kits para a Proposta */}
      <ProposalGroupingModal
        isOpen={isGroupingModalOpen}
        onClose={() => setIsGroupingModalOpen(false)}
        availableKits={availableKitsForGrouping}
        initialGroupings={proposalCustomGroupings}
        onSave={handleSaveGroupings}
        onSaveAndGenerate={handleSaveAndGenerateGroupings}
      />

      {/* Modal aviso de falta de modelo de documento vinculado */}
      {noDocumentRuleModalOpen && (
        <Modal
          isOpen={noDocumentRuleModalOpen}
          onClose={() => setNoDocumentRuleModalOpen(false)}
          title="Modelo de Documento Ausente"
        >
          <div className="p-6 space-y-4 text-center">
            <div className="w-12 h-12 rounded-full bg-amber-500/10 border border-amber-500/20 text-amber-600 dark:text-amber-400 flex items-center justify-center mx-auto">
              <AlertTriangle className="w-6 h-6" />
            </div>
            <h4 className="font-bold text-text-primary text-base">
              Não há modelo de documento vinculado para esta equipe de venda.
            </h4>
            <p className="text-xs text-text-muted">
              Acesse o cadastro da empresa na aba <strong>Documentos</strong> para vincular o modelo de Proposta Comercial a esta equipe de vendas.
            </p>
            <div className="pt-2 flex justify-center">
              <Button
                onClick={() => setNoDocumentRuleModalOpen(false)}
                className="font-bold text-xs"
              >
                Entendido
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {/* Edit Kit Composition Modal (Full Screen Wide identical to Opportunity) */}
      {kitToEdit && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-2 sm:p-4 bg-black/50 backdrop-blur-sm animate-in fade-in duration-200">
          <div className="bg-bg-deep rounded-2xl shadow-2xl w-full h-full max-w-[98vw] max-h-[98vh] flex flex-col overflow-hidden">
            <div className="p-4 border-b border-border-subtle bg-bg-surface flex justify-between items-center shrink-0">
              <h3 className="font-semibold text-lg text-text-primary flex items-center gap-2">
                Editar Kit na Oportunidade
              </h3>
              <button 
                onClick={() => {
                  handleReloadKitAfterEdit(kitToEdit.id);
                  setKitToEdit(null);
                }} 
                className="p-1.5 hover:bg-black/5 dark:hover:bg-white/5 rounded-lg transition-colors text-text-muted hover:text-text-primary"
                title="Fechar"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-4 sm:p-6 bg-bg-deep">
              <OpportunityKitForm
                isModal={true}
                modalEditKitId={kitToEdit.id}
                initialSalesTeamId={salesTeamId}
                initialSalesTeamNome={selectedTeam?.nome}
                onClose={() => {
                  handleReloadKitAfterEdit(kitToEdit.id);
                  setKitToEdit(null);
                }}
                onSuccess={() => {
                  handleReloadKitAfterEdit(kitToEdit.id);
                  setKitToEdit(null);
                }}
              />
            </div>
          </div>
        </div>
      )}

      <QuickCustomerCreateModal
        isOpen={isCustomerModalOpen}
        initialName={customerSearch}
        onClose={() => {
          setIsCustomerModalOpen(false);
          setPendingWinAfterCustomerCreate(false);
        }}
        onSuccess={async (c: any) => {
          setCustomerId(c.id);
          setCustomerCnpj(c.cnpj || '');
          setCustomerSearch(c.razao_social || c.nome_fantasia || '');
          setIsCustomerModalOpen(false);
          if (pendingWinAfterCustomerCreate) {
            await executeFinalizeSale(c.id);
          }
        }}
      />

      {/* Audit Diff Timeline Drawer / Modal */}
      <Modal
        isOpen={isHistoryDrawerOpen}
        onClose={() => setIsHistoryDrawerOpen(false)}
        title="Histórico de Auditoria & Alterações (Diffs)"
        maxWidth="3xl"
      >
        <div className="space-y-6 max-h-[75vh] overflow-y-auto p-1">
          {historyRecords.length === 0 ? (
            <p className="text-center text-text-muted py-8">Nenhum registro de histórico encontrado.</p>
          ) : (
            historyRecords.map((rec) => (
              <div key={rec.id} className="p-4 rounded-xl border border-border-subtle bg-bg-surface space-y-3">
                <div className="flex justify-between items-center">
                  <span className="font-bold text-sm text-text-primary flex items-center gap-2">
                    <Clock className="w-4 h-4 text-brand-primary" />
                    Versão {rec.versao} — {rec.usuario_nome}
                  </span>
                  <span className="text-xs text-text-muted font-mono">
                    {new Date(rec.data_movimentacao).toLocaleString('pt-BR')}
                  </span>
                </div>
                <p className="text-xs text-text-muted">{rec.descricao}</p>

                {rec.diff_changes?.mudancas_kits && rec.diff_changes.mudancas_kits.length > 0 && (
                  <div className="space-y-2 pt-2 border-t border-border-subtle">
                    <p className="text-[11px] font-bold text-text-muted uppercase">Alterações nos Kits:</p>
                    <div className="space-y-1.5">
                      {rec.diff_changes.mudancas_kits.map((kdiff: any, kidx: number) => (
                        <div key={kidx} className="p-2 rounded bg-bg-deep/50 border border-border-subtle text-xs space-y-1">
                          <p className="font-semibold text-text-primary">{kdiff.nome_kit}</p>
                          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-text-muted">
                            <div>
                              <span>Valor: </span>
                              <strong>{kdiff.valor_unitario?.de ? formatCurrency(kdiff.valor_unitario.de) : 'Novo'}</strong>
                              <span> ➔ </span>
                              <strong className="text-text-primary">{formatCurrency(kdiff.valor_unitario?.para)}</strong>
                            </div>
                            <div>
                              <span>Fator: </span>
                              <strong>{kdiff.fator?.de ? Number(kdiff.fator.de).toFixed(4) : '-'}</strong>
                              <span> ➔ </span>
                              <strong className="text-text-primary">{Number(kdiff.fator?.para || 1).toFixed(4)}</strong>
                            </div>
                            <div>
                              <span>Comissão: </span>
                              <strong>{kdiff.comissao_percentual?.de ? `${kdiff.comissao_percentual.de}%` : '-'}</strong>
                              <span> ➔ </span>
                              <strong className="text-emerald-600">{kdiff.comissao_percentual?.para}%</strong>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </Modal>

      {/* Modal 1: Formulário de Credenciais do Gerente / Admin */}
      <Modal
        isOpen={isAuthModalOpen}
        onClose={() => {
          if (!authLoading) {
            setIsAuthModalOpen(false);
            setManagerPassword('');
          }
        }}
        title="Autorização de Venda Express (Gerência)"
        maxWidth="md"
      >
        <div className="space-y-4 p-1">
          <div className="p-3.5 bg-amber-500/10 border border-amber-500/20 rounded-xl text-xs text-amber-700 dark:text-amber-400 flex items-start gap-2.5">
            <ShieldAlert className="w-5 h-5 shrink-0 text-amber-600 mt-0.5" />
            <div>
              <p className="font-bold text-amber-800 dark:text-amber-300">Margem abaixo do limite do vendedor</p>
              <p className="mt-0.5">
                Para liberar a emissão da proposta e a finalização desta venda, insira o usuário/e-mail e a senha de um Gerente ou Administrador da empresa.
              </p>
            </div>
          </div>

          {authError && (
            <div className="p-3 bg-brand-danger/10 border border-brand-danger/20 text-brand-danger rounded-xl text-xs font-semibold flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0" />
              <span>{authError}</span>
            </div>
          )}

          <div className="space-y-3">
            <div>
              <label className="block text-xs font-semibold text-text-primary mb-1">
                E-mail / Usuário do Gerente/Admin *
              </label>
              <Input
                type="email"
                placeholder="gerente@empresa.com.br"
                value={managerEmail}
                onChange={(e) => setManagerEmail(e.target.value)}
                disabled={authLoading}
                className="w-full text-sm"
                autoFocus
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-text-primary mb-1">
                Senha de Acesso do Gerente/Admin *
              </label>
              <Input
                type="password"
                placeholder="••••••••"
                value={managerPassword}
                onChange={(e) => setManagerPassword(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') handleValidateManagerCredentials();
                }}
                disabled={authLoading}
                className="w-full text-sm font-mono"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2.5 pt-3 border-t border-border-subtle">
            <Button
              variant="outline"
              onClick={() => {
                setIsAuthModalOpen(false);
                setManagerPassword('');
              }}
              disabled={authLoading}
              className="text-text-muted"
            >
              Cancelar
            </Button>
            <Button
              onClick={handleValidateManagerCredentials}
              disabled={authLoading || !managerEmail.trim() || !managerPassword.trim()}
              className="bg-amber-600 hover:bg-amber-700 text-white font-bold px-4"
            >
              {authLoading ? <Loader2 className="w-4 h-4 animate-spin mr-2" /> : <KeyRound className="w-4 h-4 mr-2" />}
              Continuar Autorização
            </Button>
          </div>
        </div>
      </Modal>

      {/* Modal 2: Confirmação da Aprovação pelo Gerente */}
      <Modal
        isOpen={showConfirmApprovalModal}
        onClose={() => {
          if (!authLoading) {
            setShowConfirmApprovalModal(false);
          }
        }}
        title="Confirmar Aprovação da Venda"
        maxWidth="md"
      >
        <div className="space-y-4 p-2 text-center">
          <div className="w-14 h-14 bg-amber-500/15 text-amber-600 rounded-2xl flex items-center justify-center mx-auto shadow-inner">
            <ShieldCheck className="w-8 h-8" />
          </div>

          <div className="space-y-1.5">
            <h3 className="text-lg font-bold text-text-primary">
              Deseja realmente aprovar a venda?
            </h3>
            <p className="text-sm text-text-muted max-w-sm mx-auto">
              Ao confirmar com suas credenciais de gerência, os fatores com desconto especial serão autorizados, liberando a geração de propostas e a finalização da venda.
            </p>
          </div>

          <div className="p-3 bg-bg-surface border border-border-subtle rounded-xl text-left text-xs space-y-1">
            <p className="text-text-muted">Aprovador identificado: <strong className="text-text-primary">{managerEmail}</strong></p>
            <p className="text-text-muted">Operação: <span className="font-semibold text-amber-600">Aprovação de Margem em Venda Express</span></p>
          </div>

          <div className="grid grid-cols-2 gap-3 pt-2">
            <Button
              variant="outline"
              onClick={() => {
                setShowConfirmApprovalModal(false);
                setManagerPassword('');
              }}
              disabled={authLoading}
              className="w-full font-semibold"
            >
              CANCELAR
            </Button>
            <Button
              onClick={handleConfirmAuthorizeManager}
              disabled={authLoading}
              className="w-full bg-emerald-600 hover:bg-emerald-700 text-white font-bold shadow-md flex items-center justify-center gap-2"
            >
              {authLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Check className="w-4 h-4" />}
              SIM, APROVAR VENDA
            </Button>
          </div>
        </div>
      </Modal>

      {/* Modal 3: Finalizar Venda Express (Ganha / Perdida) */}
      <Modal
        isOpen={isFinalizeModalOpen}
        onClose={() => {
          if (!finalizing) setIsFinalizeModalOpen(false);
        }}
        title="Finalizar Venda Express"
        maxWidth="lg"
      >
        <div className="space-y-5 p-1">
          <p className="text-sm text-text-muted">
            Informe o resultado comercial desta Venda Express para concluir o processo no sistema.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {/* Card GANHO */}
            <div
              onClick={() => setFinalizeStatus('GANHO')}
              className={`p-4 rounded-xl border-2 cursor-pointer transition-all flex flex-col items-start gap-2.5 ${
                finalizeStatus === 'GANHO'
                  ? 'border-emerald-500 bg-emerald-500/10 shadow-sm'
                  : 'border-border-subtle bg-bg-surface hover:border-border-hover'
              }`}
            >
              <div className="flex items-center justify-between w-full">
                <div className="w-9 h-9 rounded-lg bg-emerald-500/20 text-emerald-600 flex items-center justify-center">
                  <CheckCircle2 className="w-5 h-5" />
                </div>
                <input
                  type="radio"
                  name="finalize_status"
                  checked={finalizeStatus === 'GANHO'}
                  onChange={() => setFinalizeStatus('GANHO')}
                  className="accent-emerald-600 w-4 h-4"
                />
              </div>
              <div>
                <h4 className="font-bold text-sm text-text-primary">Venda Ganha</h4>
                <p className="text-xs text-text-muted mt-0.5">
                  Proposta aceita pelo cliente. A venda será marcada como <strong>GANHO</strong> e preparada para faturamento/integração.
                </p>
              </div>
            </div>

            {/* Card PERDIDO */}
            <div
              onClick={() => setFinalizeStatus('PERDIDO')}
              className={`p-4 rounded-xl border-2 cursor-pointer transition-all flex flex-col items-start gap-2.5 ${
                finalizeStatus === 'PERDIDO'
                  ? 'border-rose-500 bg-rose-500/10 shadow-sm'
                  : 'border-border-subtle bg-bg-surface hover:border-border-hover'
              }`}
            >
              <div className="flex items-center justify-between w-full">
                <div className="w-9 h-9 rounded-lg bg-rose-500/20 text-rose-600 flex items-center justify-center">
                  <XCircle className="w-5 h-5" />
                </div>
                <input
                  type="radio"
                  name="finalize_status"
                  checked={finalizeStatus === 'PERDIDO'}
                  onChange={() => setFinalizeStatus('PERDIDO')}
                  className="accent-rose-600 w-4 h-4"
                />
              </div>
              <div>
                <h4 className="font-bold text-sm text-text-primary">Venda Perdida</h4>
                <p className="text-xs text-text-muted mt-0.5">
                  Cliente desistiu ou declinou. A venda será arquivada como <strong>PERDIDO</strong> com o motivo registrado.
                </p>
              </div>
            </div>
          </div>

          {finalizeStatus === 'GANHO' && (
            <div className="space-y-3 animate-fadeIn">
              <div className="p-3.5 rounded-xl border border-cyan-500/30 bg-cyan-500/10 text-cyan-900 dark:text-cyan-200 text-xs flex items-start gap-2.5">
                <FileText className="w-4 h-4 text-cyan-600 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <p className="font-bold">Envio da Ficha Cadastral ao cliente</p>
                  <p>
                    {customerId
                      ? <>O cliente já possui cadastro. A ficha será enviada <strong>pré-preenchida</strong> para validação/alteração; ao confirmar, o cadastro será atualizado automaticamente.</>
                      : <>Cliente <strong>{customerSearch || 'sem cadastro'}</strong> ainda não cadastrado. O cliente receberá o formulário para preenchimento (com consulta automática de CNPJ) e o cadastro será criado ao confirmar.</>}
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="block text-xs font-semibold text-text-primary">WhatsApp do Cliente</label>
                  <Input
                    type="tel"
                    placeholder="(65) 99999-9999"
                    value={recipientWhatsapp}
                    onChange={(e) => setRecipientWhatsapp(e.target.value)}
                    disabled={finalizing}
                    className="w-full text-sm"
                  />
                </div>
                <div className="space-y-1">
                  <label className="block text-xs font-semibold text-text-primary">E-mail do Cliente</label>
                  <Input
                    type="email"
                    placeholder="cliente@empresa.com.br"
                    value={recipientEmail}
                    onChange={(e) => setRecipientEmail(e.target.value)}
                    disabled={finalizing}
                    className="w-full text-sm"
                  />
                </div>
              </div>
              <p className="text-[11px] text-text-muted">Informe ao menos um canal. O link será enviado por WhatsApp (sessão QR Code da Mensageria) e/ou e-mail.</p>
              {finalizeModalError && (
                <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-600 text-xs font-semibold flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                  <span>{finalizeModalError}</span>
                </div>
              )}
            </div>
          )}

          {finalizeStatus === 'PERDIDO' && (
            <div className="space-y-1.5 animate-fadeIn">
              <label className="block text-xs font-semibold text-text-primary">
                Motivo da Perda da Venda *
              </label>
              <textarea
                value={motivoPerda}
                onChange={(e) => setMotivoPerda(e.target.value)}
                placeholder="Descreva detalhadamente o motivo da perda (ex: preço do concorrente, adiamento do projeto, etc)..."
                rows={3}
                className="w-full text-sm p-3 rounded-xl border border-border-subtle bg-bg-surface text-text-primary focus:border-rose-500 focus:ring-1 focus:ring-rose-500 outline-none transition-colors resize-none"
                disabled={finalizing}
              />
            </div>
          )}

          <div className="flex justify-end gap-2.5 pt-3 border-t border-border-subtle">
            <Button
              variant="outline"
              onClick={() => setIsFinalizeModalOpen(false)}
              disabled={finalizing}
              className="text-text-muted"
            >
              Cancelar
            </Button>
            <Button
              onClick={handleFinalizeSale}
              disabled={finalizing || (finalizeStatus === 'PERDIDO' && !motivoPerda.trim())}
              className={`font-bold px-5 ${
                finalizeStatus === 'GANHO'
                  ? 'bg-emerald-600 hover:bg-emerald-700 text-white'
                  : 'bg-rose-600 hover:bg-rose-700 text-white'
              }`}
            >
              {finalizing ? (
                <Loader2 className="w-4 h-4 animate-spin mr-2" />
              ) : finalizeStatus === 'GANHO' ? (
                <CheckCircle2 className="w-4 h-4 mr-2" />
              ) : (
                <XCircle className="w-4 h-4 mr-2" />
              )}
              Confirmar {finalizeStatus === 'GANHO' ? 'Venda Ganha e Enviar Ficha' : 'Oportunidade Perdida'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Modal 4: Reenviar link da Ficha Cadastral */}
      <Modal
        isOpen={isResendModalOpen}
        onClose={() => { if (!resendingOnboarding) setIsResendModalOpen(false); }}
        title="Enviar Link da Ficha Cadastral"
        maxWidth="md"
      >
        <div className="space-y-4 p-1">
          <p className="text-sm text-text-muted">Confirme os contatos do cliente. O link será enviado imediatamente por WhatsApp e/ou E-mail.</p>
          {resendModalError && (
            <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/30 text-rose-600 text-xs font-semibold flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{resendModalError}</span>
            </div>
          )}
          <div className="space-y-3">
            <div className="space-y-1">
              <label className="block text-xs font-semibold text-text-primary">WhatsApp do Cliente</label>
              <Input type="tel" value={recipientWhatsapp} onChange={(e) => setRecipientWhatsapp(e.target.value)} disabled={resendingOnboarding} placeholder="(65) 99999-9999" className="w-full text-sm" />
            </div>
            <div className="space-y-1">
              <label className="block text-xs font-semibold text-text-primary">E-mail do Cliente</label>
              <Input type="email" value={recipientEmail} onChange={(e) => setRecipientEmail(e.target.value)} disabled={resendingOnboarding} placeholder="cliente@empresa.com.br" className="w-full text-sm" />
            </div>
          </div>
          <div className="flex justify-end gap-2.5 pt-3 border-t border-border-subtle">
            <Button variant="outline" onClick={() => setIsResendModalOpen(false)} disabled={resendingOnboarding}>Cancelar</Button>
            <Button onClick={handleResendOnboarding} disabled={resendingOnboarding} className="bg-cyan-600 hover:bg-cyan-700 text-white font-bold flex items-center gap-2">
              {resendingOnboarding ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              Enviar Link
            </Button>
          </div>
        </div>
      </Modal>

      {/* Modal 5: Dados preenchidos na Ficha Cadastral */}
      <Modal
        isOpen={isFichaDataModalOpen}
        onClose={() => setIsFichaDataModalOpen(false)}
        title="Ficha Cadastral do Cliente — Dados Preenchidos"
        maxWidth="4xl"
      >
        {onboardingLink?.submitted_data ? (
          <FichaCadastralDataViewer
            data={onboardingLink.submitted_data}
            attachments={onboardingLink.attachments || []}
            submittedAt={onboardingLink.submitted_at}
            approvedAt={onboardingLink.approved_at}
          />
        ) : (
          <p className="text-center text-text-muted py-8">O cliente ainda não enviou a ficha.</p>
        )}
      </Modal>
      {/* Modal 6: Confirmação Estruturada de Envio ao Inside ERP */}
      <Modal
        isOpen={isErpConfirmModalOpen}
        onClose={() => {
          if (!sendingErp) setIsErpConfirmModalOpen(false);
        }}
        title="Confirmar Envio ao Inside ERP"
        maxWidth="2xl"
      >
        <div className="space-y-4 text-xs">
          <div className="p-3.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-start gap-3">
            <div className="p-2 rounded-xl bg-emerald-600 text-white shrink-0">
              <ShieldCheck className="w-5 h-5" />
            </div>
            <div>
              <p className="font-bold text-sm text-emerald-900 dark:text-emerald-200">
                Pré-validação 100% aprovada — Pronto para integração
              </p>
              <p className="text-emerald-800/90 dark:text-emerald-300/90 mt-0.5">
                Destino: <strong>{erpPrecheck?.destino || 'Inside ERP — Empresa 1 (Stelmat) • Unidade 2606'}</strong>
              </p>
            </div>
          </div>

          {/* Resumo Cadastral e Operacional */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 p-3.5 rounded-xl bg-bg-surface border border-border-subtle">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-text-muted block">Proposta / Cliente</span>
              <p className="font-bold text-text-primary mt-0.5 truncate">
                {numeroOrcamento ? `${numeroOrcamento} — ` : ''}{erpPrecheck?.customer?.nome || customerSearch || 'Cliente'}
              </p>
              <p className="font-mono text-[11px] text-text-muted">{erpPrecheck?.customer?.documento || customerCnpj}</p>
            </div>
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-text-muted block">Representante &amp; Pagamento</span>
              <p className="font-semibold text-text-primary mt-0.5 truncate">
                {erpPrecheck?.vendedor?.name || 'Representante'}{' '}
                {erpPrecheck?.vendedor?.codigo_service ? (
                  <span className="font-mono text-emerald-700 dark:text-emerald-400">(#{erpPrecheck.vendedor.codigo_service})</span>
                ) : null}
              </p>
              <p className="text-[11px] text-text-muted truncate">
                {erpPrecheck?.forma_pagamento?.descricao || 'Forma de Pagamento'}{' '}
                {erpPrecheck?.forma_pagamento?.codigo_service ? (
                  <span className="font-mono">(#{erpPrecheck.forma_pagamento.codigo_service})</span>
                ) : null}
              </p>
            </div>
          </div>

          {/* Lista de Produtos Físicos */}
          {(erpPrecheck?.produtos && erpPrecheck.produtos.length > 0) && (
            <div className="space-y-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-text-muted block">
                Produtos Físicos a Vincular ({erpPrecheck.produtos.length})
              </span>
              <div className="rounded-xl border border-border-subtle overflow-hidden divide-y divide-border-subtle bg-bg-surface max-h-36 overflow-y-auto">
                {erpPrecheck.produtos.map((p, idx) => (
                  <div key={`p-${p.codigo}-${idx}`} className="px-3 py-2 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <span className="font-mono font-bold text-sky-700 dark:text-sky-400 mr-2">#{p.codigo}</span>
                      <span className="font-medium text-text-primary truncate">{p.descricao}</span>
                    </div>
                    <div className="text-right shrink-0 font-mono">
                      <span className="text-text-muted mr-2">{p.quantidade}x</span>
                      <strong className="text-text-primary">
                        R$ {Number(p.valor_total || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2 })}
                      </strong>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Lista de Serviços de Cobrança Única / Implantação */}
          {(erpPrecheck?.servicos && erpPrecheck.servicos.length > 0) && (
            <div className="space-y-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-text-muted block">
                Serviços de Implantação / Cobrança Única ({erpPrecheck.servicos.length})
              </span>
              <div className="rounded-xl border border-border-subtle overflow-hidden divide-y divide-border-subtle bg-bg-surface max-h-32 overflow-y-auto">
                {erpPrecheck.servicos.map((s, idx) => (
                  <div key={`s-${s.codigo}-${idx}`} className="px-3 py-2 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <span className="font-mono font-bold text-cyan-700 dark:text-cyan-400 mr-2">#{s.codigo}</span>
                      <span className="font-medium text-text-primary truncate">{s.descricao}</span>
                    </div>
                    <div className="text-right shrink-0 font-mono">
                      <span className="text-text-muted mr-2">{s.quantidade}x</span>
                      <strong className="text-text-primary">
                        R$ {Number(s.valor_total || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2 })}
                      </strong>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Lista de Mensalidade / Recorrência Mensal + Escolha do Dia de Vencimento */}
          {(erpPrecheck?.recorrencias && erpPrecheck.recorrencias.length > 0) && (
            <div className="space-y-2.5 p-3.5 rounded-xl border border-emerald-500/35 bg-emerald-500/5">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-800 dark:text-emerald-300">
                  Mensalidade / Monitoramento Mensal — Modalidade V ({erpPrecheck.recorrencias.length})
                </span>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-600/15 text-emerald-800 dark:text-emerald-300">
                  Faturamento Recorrente Ativo
                </span>
              </div>
              <div className="rounded-lg border border-border-subtle overflow-hidden divide-y divide-border-subtle bg-bg-surface">
                {erpPrecheck.recorrencias.map((r, idx) => (
                  <div key={`r-${r.codigo}-${idx}`} className="px-3 py-2 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <span className="font-mono font-bold text-emerald-700 dark:text-emerald-400 mr-2">#{r.codigo}</span>
                      <span className="font-medium text-text-primary truncate">{r.descricao}</span>
                    </div>
                    <div className="text-right shrink-0 font-mono">
                      <span className="text-text-muted mr-2">{r.quantidade}x</span>
                      <strong className="text-emerald-700 dark:text-emerald-400">
                        R$ {Number(r.valor_total || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2 })}/mês
                      </strong>
                    </div>
                  </div>
                ))}
              </div>

              <div className="pt-1">
                <label className="block text-[11px] font-bold text-text-primary mb-1.5">
                  Escolha o Dia de Vencimento da Mensalidade no Inside ERP:
                </label>
                <div className="grid grid-cols-4 gap-2">
                  {[5, 10, 15, 25].map((dia) => {
                    const isSelected = selectedDiaVencimento === dia;
                    return (
                      <button
                        key={dia}
                        type="button"
                        onClick={() => setSelectedDiaVencimento(dia)}
                        className={`py-2 px-3 rounded-lg font-mono font-bold text-xs border transition-all cursor-pointer ${
                          isSelected
                            ? 'bg-emerald-700 text-white border-emerald-700 shadow-xs ring-2 ring-emerald-500/40'
                            : 'bg-bg-surface text-text-primary border-border-strong hover:border-emerald-600/50'
                        }`}
                      >
                        Dia {String(dia).padStart(2, '0')}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          )}

          {/* Totais Consolidados */}
          {erpPrecheck?.totals && (
            <div className="grid grid-cols-2 gap-2.5 p-3 rounded-xl bg-bg-deep/50 border border-border-subtle">
              <div>
                <span className="text-[10px] font-bold uppercase text-text-muted block">Total Venda Única</span>
                <span className="text-sm font-extrabold text-text-primary font-mono">
                  R$ {erpPrecheck.totals.valor_venda_unica.toLocaleString('pt-BR', { minimumFractionDigits: 2 })}
                </span>
              </div>
              <div>
                <span className="text-[10px] font-bold uppercase text-text-muted block">Total Recorrência Mensal</span>
                <span className="text-sm font-extrabold text-emerald-700 dark:text-emerald-400 font-mono">
                  R$ {erpPrecheck.totals.valor_mensal_recorrencia.toLocaleString('pt-BR', { minimumFractionDigits: 2 })}/mês
                </span>
              </div>
            </div>
          )}

          <p className="text-[11px] text-text-muted leading-relaxed">
            Ao confirmar, o Cerberus abrirá o Prospect/Orçamento em status <strong>Aberto</strong> no Inside ERP, vinculará todos os produtos e serviços acima e marcará esta Venda Express como <strong>Enviado ao ERP</strong>.
          </p>

          <div className="flex items-center justify-end gap-2.5 pt-2 border-t border-border-subtle">
            <Button
              type="button"
              variant="outline"
              onClick={() => setIsErpConfirmModalOpen(false)}
              disabled={sendingErp}
              className="font-semibold"
            >
              Cancelar
            </Button>
            <Button
              type="button"
              onClick={handleConfirmSendToErp}
              disabled={sendingErp}
              className="bg-emerald-700 hover:bg-emerald-800 text-white font-bold flex items-center gap-2 shadow-sm"
            >
              {sendingErp ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              {sendingErp ? 'Enviando ao Inside ERP...' : 'Confirmar e Enviar ao Inside ERP'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Modal de Visualização, Download em PDF e Envio de Proposta Comercial (WhatsApp / E-mail) */}
      {budgetIdParam && (
        <ExpressProposalModal
          isOpen={isProposalModalOpen}
          budgetId={budgetIdParam}
          initialWhatsapp={onboardingLink?.recipient_whatsapp || customerContact.telefone || ''}
          initialEmail={onboardingLink?.recipient_email || customerContact.email || ''}
          onClose={() => setIsProposalModalOpen(false)}
          onNoDocumentRule={() => setNoDocumentRuleModalOpen(true)}
          onSentSuccess={async (sentRes) => {
            if (sentRes?.status) {
              setBudgetStatus(sentRes.status);
            }
            if (sentRes?.proposal_delivery) {
              setProposalDelivery(sentRes.proposal_delivery);
            }
            await loadBudgetForEdit(budgetIdParam);
          }}
        />
      )}
    </div>
  );
}

export default ExpressSalesForm;
