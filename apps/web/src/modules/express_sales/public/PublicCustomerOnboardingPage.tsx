import { useState, useEffect } from 'react';
import { useParams } from 'react-router-dom';
import axios from 'axios';

interface ContatoAcionamento {
  nome: string;
  celular: string;
  vinculo: string;
}

interface UnidadeAdicional {
  cnpj: string;
  endereco: string;
}

interface AttachmentItem {
  id: string;
  doc_key: string;
  doc_label: string;
  file_name: string;
  file_url?: string;
  file_size: number;
  uploaded_at: string;
}

interface LockedFichaState {
  status: string;
  numero_orcamento?: string;
  vendedor_nome?: string;
  company_nome?: string;
  customer_summary?: string;
  attachments_count?: number;
  submitted_at?: string | null;
  approved_at?: string | null;
}

const EMAIL_CONTRATOS = 'contratos@stelseg.com.br';
const VERSAO = 'FC-CLI · Versão VF · 19/11/2026';
const MIN_CONTATOS = 2;
const MAX_CONTATOS = 5;
const MAX_UNIDADES = 20;
const UFS = 'AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split(' ');

const only = (v: string, re: RegExp) => String(v || '').replace(re, '');

const masks: Record<string, (v: string) => string> = {
  cpf: (v: string) => {
    const d = only(v, /\D/g).slice(0, 11);
    return d
      .replace(/(\d{3})(\d)/, '$1.$2')
      .replace(/(\d{3})(\d)/, '$1.$2')
      .replace(/(\d{3})(\d{1,2})$/, '$1-$2');
  },
  cnpj: (v: string) => {
    const d = only(String(v || '').toUpperCase(), /[^0-9A-Z]/g).slice(0, 14);
    return d
      .replace(/^(\w{2})(\w)/, '$1.$2')
      .replace(/^(\w{2})\.(\w{3})(\w)/, '$1.$2.$3')
      .replace(/\.(\w{3})(\w)/, '.$1/$2')
      .replace(/(\w{4})(\w{1,2})$/, '$1-$2');
  },
  cep: (v: string) => {
    const d = only(v, /\D/g).slice(0, 8);
    return d.replace(/(\d{5})(\d)/, '$1-$2');
  },
  tel: (v: string) => {
    const d = only(v, /\D/g).slice(0, 11);
    if (d.length > 10) return d.replace(/(\d{2})(\d{5})(\d{0,4})/, '($1) $2-$3');
    return d.replace(/(\d{2})(\d{4})(\d{0,4})/, '($1) $2-$3').replace(/-$/, '');
  },
  uf: (v: string) => only(String(v || '').toUpperCase(), /[^A-Z]/g).slice(0, 2),
};

function cpfOk(v: string): boolean {
  const d = only(v, /\D/g);
  if (d.length !== 11 || /^(\d)\1+$/.test(d)) return false;
  for (let t = 9; t < 11; t++) {
    let s = 0;
    for (let i = 0; i < t; i++) s += +d[i] * (t + 1 - i);
    if (((s * 10) % 11) % 10 !== +d[t]) return false;
  }
  return true;
}

function cnpjOk(v: string): boolean {
  const c = only(String(v || '').toUpperCase(), /[^0-9A-Z]/g);
  if (!/^[0-9A-Z]{12}\d{2}$/.test(c) || /^(\d)\1+$/.test(c)) return false;
  const val = (ch: string) => ch.charCodeAt(0) - 48;
  const dv = (n: number) => {
    let s = 0;
    let p = 2;
    for (let i = n - 1; i >= 0; i--) {
      s += val(c[i]) * p;
      p = p === 9 ? 2 : p + 1;
    }
    const r = s % 11;
    return r < 2 ? 0 : 11 - r;
  };
  return dv(12) === +c[12] && dv(13) === +c[13];
}

const emailOk = (v: string) => /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(String(v || '').trim());
const telOk = (v: string) => only(v, /\D/g).length >= 10;
const cepOk = (v: string) => only(v, /\D/g).length === 8;

const isLocalDev =
  typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') &&
  import.meta.env.DEV;

const publicApi = axios.create({
  baseURL: import.meta.env.VITE_API_URL || (isLocalDev ? 'http://localhost:8000' : '/api'),
});

export function PublicCustomerOnboardingPage() {
  const { token } = useParams<{ token: string }>();

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [cnpjLoading, setCnpjLoading] = useState(false);
  const [cnpjFeedback, setCnpjFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [lastConsultedCnpj, setLastConsultedCnpj] = useState<string>('');
  const [cepLoading, setCepLoading] = useState(false);
  const [uploadingDocKey, setUploadingDocKey] = useState<string | null>(null);
  const [hasExistingCustomer, setHasExistingCustomer] = useState(false);
  const [lockedInfo, setLockedInfo] = useState<LockedFichaState | null>(null);
  const [rejectionReason, setRejectionReason] = useState<string | null>(null);
  const [attachments, setAttachments] = useState<AttachmentItem[]>([]);
  const [errosValidacao, setErrosValidacao] = useState<string[]>([]);

  const [form, setForm] = useState<Record<string, any>>({
    tipo: 'PJ',
    proposta: '',
    vendedor: '',
    pf_nome: '',
    pf_nome_social: '',
    pf_cpf: '',
    pf_doc_tipo: '',
    pf_rg: '',
    pf_nasc: '',
    pf_nac: 'Brasileira',
    pf_ec: '',
    pf_prof: '',
    pf_tem_proc: false,
    proc_nome: '',
    proc_cpf: '',
    proc_doc: '',
    proc_email: '',
    proc_cel: '',
    proc_inst: '',
    pj_razao: '',
    pj_cnpj: '',
    pj_fantasia: '',
    pj_ie: '',
    pj_im: '',
    pj_abertura: '',
    pj_cnae: '',
    pj_ent: 'Sociedade empresária (Ltda., S.A.) ou sociedade unipessoal',
    pj_regime: '',
    rep_nome: '',
    rep_cpf: '',
    rep_cargo: '',
    rep_poderes: 'Contrato social / estatuto',
    rep_email: '',
    rep_cel: '',
    tem_sig2: false,
    sig2_nome: '',
    sig2_cpf: '',
    sig2_cargo: '',
    sig2_email: '',
    sig2_cel: '',
    end_cep: '',
    end_log: '',
    end_num: '',
    end_comp: '',
    end_bairro: '',
    end_mun: '',
    end_uf: 'MT',
    pf_cel: '',
    pf_email: '',
    pj_tel: '',
    pj_fin: '',
    pj_fin_nome: '',
    pj_fin_tel: '',
    email_fin: '',
    email_not: '',
    local_igual: true,
    loc_cep: '',
    loc_end: '',
    loc_mun: '',
    loc_uf: 'MT',
    loc_tipo: '',
    loc_ref: '',
    loc_resp: '',
    loc_resp_nome: '',
    loc_resp_cel: '',
    loc_hor: '',
    loc_net: '',
    contatos: [
      { nome: '', celular: '', vinculo: '' },
      { nome: '', celular: '', vinculo: '' },
      { nome: '', celular: '', vinculo: '' },
    ] as ContatoAcionamento[],
    unidades: [] as UnidadeAdicional[],
    documentos_marcados: {} as Record<string, boolean>,
    ciencia: { a: false, b: false, c: false },
    declaracoes: { ver: false, cont: false, cred: false, lgpd: false },
  });

  useEffect(() => {
    if (!token) return;
    loadFicha();
  }, [token]);

  const loadFicha = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const res = await publicApi.get(`/sales-budgets/public/ficha-cadastral/${token}`);
      const d = res.data;
      if (d?.locked) {
        setLockedInfo({
          status: d.status || 'PREENCHIDO_AGUARDANDO_APROVACAO',
          numero_orcamento: d.numero_orcamento || '',
          vendedor_nome: d.vendedor_nome || '',
          company_nome: d.company_nome || 'STELSEG / STELMAT',
          customer_summary: d.customer_summary || '',
          attachments_count: Number(d.attachments_count || 0),
          submitted_at: d.submitted_at || null,
          approved_at: d.approved_at || null,
        });
        return;
      }
      setLockedInfo(null);
      setHasExistingCustomer(Boolean(d.has_existing_customer));
      setRejectionReason(d.status === 'REJEITADO' && d.rejection_reason ? String(d.rejection_reason) : null);
      setAttachments(d.attachments || []);
      const sourceData = d.submitted_data || d.prefill_data || {};
      setForm(prev => {
        const merged = {
          ...prev,
          ...sourceData,
          proposta: sourceData.proposta || d.numero_orcamento || '',
          vendedor: sourceData.vendedor || d.vendedor_nome || '',
        };
        if (merged.pf_cpf) merged.pf_cpf = masks.cpf(merged.pf_cpf);
        if (merged.pj_cnpj) {
          merged.pj_cnpj = masks.cnpj(merged.pj_cnpj);
          const initRaw = only(merged.pj_cnpj, /[^0-9A-Z]/g);
          if (initRaw.length === 14) setLastConsultedCnpj(initRaw);
        }
        if (merged.end_cep) merged.end_cep = masks.cep(merged.end_cep);
        if (merged.pf_cel) merged.pf_cel = masks.tel(merged.pf_cel);
        if (merged.pj_tel) merged.pj_tel = masks.tel(merged.pj_tel);
        if (merged.pj_fin_tel) merged.pj_fin_tel = masks.tel(merged.pj_fin_tel);
        if (merged.loc_resp_cel) merged.loc_resp_cel = masks.tel(merged.loc_resp_cel);
        if (!merged.pj_fin_nome && merged.pj_fin) {
          const parts = String(merged.pj_fin).split(/\s*[—\-/]\s*/);
          merged.pj_fin_nome = parts[0]?.trim() || String(merged.pj_fin);
          if (!merged.pj_fin_tel && parts[1]) merged.pj_fin_tel = masks.tel(parts[1]);
        }
        if (!merged.loc_resp_nome && merged.loc_resp) {
          const parts = String(merged.loc_resp).split(/\s*[—\-/]\s*/);
          merged.loc_resp_nome = parts[0]?.trim() || String(merged.loc_resp);
          if (!merged.loc_resp_cel && parts[1]) merged.loc_resp_cel = masks.tel(parts[1]);
        }
        if (!Array.isArray(merged.contatos) || merged.contatos.length < MIN_CONTATOS) {
          merged.contatos = [
            { nome: '', celular: '', vinculo: '' },
            { nome: '', celular: '', vinculo: '' },
            { nome: '', celular: '', vinculo: '' },
          ];
        }
        if (!Array.isArray(merged.unidades)) {
          merged.unidades = [];
        }
        return merged;
      });
    } catch (err: any) {
      setLoadError(err.response?.data?.detail || 'Não foi possível carregar a Ficha Cadastral. Verifique o link recebido.');
    } finally {
      setLoading(false);
    }
  };

  const setField = (name: string, value: any, maskKey?: string) => {
    const val = maskKey && masks[maskKey] ? masks[maskKey](String(value)) : value;
    setForm(prev => ({ ...prev, [name]: val }));
  };

  const getEmptyPjDependentFields = () => ({
    pj_razao: '',
    pj_fantasia: '',
    pj_ie: '',
    pj_im: '',
    pj_abertura: '',
    pj_cnae: '',
    pj_ent: 'Sociedade empresária (Ltda., S.A.) ou sociedade unipessoal',
    pj_regime: '',
    rep_nome: '',
    rep_cpf: '',
    rep_cargo: '',
    rep_poderes: 'Contrato social / estatuto',
    rep_email: '',
    rep_cel: '',
    tem_sig2: false,
    sig2_nome: '',
    sig2_cpf: '',
    sig2_cargo: '',
    sig2_email: '',
    sig2_cel: '',
    end_cep: '',
    end_log: '',
    end_num: '',
    end_comp: '',
    end_bairro: '',
    end_mun: '',
    end_uf: 'MT',
    pj_tel: '',
    pj_fin: '',
    pj_fin_nome: '',
    pj_fin_tel: '',
    email_fin: '',
    email_not: '',
  });

  const handleLookupCnpj = async (rawCnpj?: string) => {
    const target = only(String(rawCnpj ?? form.pj_cnpj ?? '').toUpperCase(), /[^0-9A-Z]/g);
    if (target.length !== 14) {
      setCnpjFeedback({ type: 'err', text: 'Digite os 14 dígitos do CNPJ antes de consultar.' });
      return;
    }
    setCnpjLoading(true);
    setCnpjFeedback(null);
    // Descarta imediatamente qualquer herança da consulta anterior antes de preencher o novo CNPJ
    setForm(prev => ({
      ...prev,
      ...getEmptyPjDependentFields(),
      pj_cnpj: masks.cnpj(target),
    }));
    try {
      const res = await publicApi.get(`/sales-budgets/public/ficha-cadastral/${token}/cnpj/${target}`);
      const nd = res.data?.normalizedData || res.data;
      if (nd) {
        const razao = nd.razaoSocial || nd.razao_social || '';
        const fantasia = nd.nomeFantasia || nd.nome_fantasia || '';
        const rawAbertura = nd.dataAbertura || nd.data_abertura || '';

        const primaryCnaeObj =
          Array.isArray(nd.atividadePrincipal) && nd.atividadePrincipal.length > 0
            ? nd.atividadePrincipal[0]
            : nd.cnae_principal;
        const cnaeStr = primaryCnaeObj?.codigo
          ? `${primaryCnaeObj.codigo} - ${primaryCnaeObj.descricao || ''}`
          : '';

        let dtAbertura = '';
        if (rawAbertura && /^\d{2}\/\d{2}\/\d{4}$/.test(rawAbertura)) {
          const [dd, mm, yyyy] = rawAbertura.split('/');
          dtAbertura = `${yyyy}-${mm}-${dd}`;
        } else if (rawAbertura && /^\d{4}-\d{2}-\d{2}/.test(rawAbertura)) {
          dtAbertura = rawAbertura.slice(0, 10);
        }

        const firstTel = String(nd.telefone || '').split('/')[0].trim();
        const maskedTel = firstTel ? masks.tel(firstTel) : '';
        const cnpjEmail = String(nd.email || '').trim();

        let regimeSugerido = '';
        if (nd.simei?.optante === true) {
          regimeSugerido = 'MEI';
        } else if (nd.simples?.optante === true) {
          regimeSugerido = 'Simples Nacional';
        }

        let entSugerida = 'Sociedade empresária (Ltda., S.A.) ou sociedade unipessoal';
        const nat = String(nd.naturezaJuridica || '').toUpperCase();
        if (nat.includes('EMPRESARIO') || nat.includes('INDIVIDUAL')) {
          entSugerida = 'Empresário individual / MEI';
        } else if (nat.includes('CONDOMINIO')) {
          entSugerida = 'Condomínio';
        } else if (nat.includes('ASSOCIACAO')) {
          entSugerida = 'Associação';
        } else if (nat.includes('COOPERATIVA')) {
          entSugerida = 'Cooperativa';
        } else if (nat.includes('PUBLIC')) {
          entSugerida = 'Órgão público';
        }

        // Sócio/administrador retornado exclusivamente por ESTE CNPJ (ou vazio caso não possua QSA)
        const qsaList = Array.isArray(nd.qsa) ? nd.qsa : [];
        const qsaFirst = qsaList.length > 0 ? qsaList[0] : null;
        const qsaSecond = qsaList.length > 1 ? qsaList[1] : null;
        const qsaNome = qsaFirst?.nome_rep_legal || qsaFirst?.nome || '';
        const qsaCargo = qsaFirst?.qualificacao ? String(qsaFirst.qualificacao).replace(/^\d+-/, '').trim() : '';
        const qsa2Nome = qsaSecond?.nome_rep_legal || qsaSecond?.nome || '';
        const qsa2Cargo = qsaSecond?.qualificacao ? String(qsaSecond.qualificacao).replace(/^\d+-/, '').trim() : '';

        setLastConsultedCnpj(target);
        setForm(prev => ({
          ...prev,
          ...getEmptyPjDependentFields(),
          pj_cnpj: masks.cnpj(target),
          pj_razao: razao,
          pj_fantasia: fantasia,
          pj_abertura: dtAbertura,
          pj_cnae: cnaeStr,
          pj_ent: entSugerida,
          pj_regime: regimeSugerido,
          rep_nome: qsaNome,
          rep_cargo: qsaCargo,
          rep_email: cnpjEmail,
          rep_cel: maskedTel,
          sig2_nome: qsa2Nome,
          sig2_cargo: qsa2Cargo,
          end_cep: nd.endereco?.cep ? masks.cep(nd.endereco.cep) : '',
          end_log: nd.endereco?.logradouro || '',
          end_num: nd.endereco?.numero || '',
          end_comp: nd.endereco?.complemento || '',
          end_bairro: nd.endereco?.bairro || '',
          end_mun: nd.endereco?.municipio || '',
          end_uf: nd.endereco?.uf || 'MT',
          pj_tel: maskedTel,
          email_fin: cnpjEmail,
          email_not: cnpjEmail,
        }));

        setCnpjFeedback({
          type: 'ok',
          text: `Dados carregados da Receita Federal: ${razao || target}. Confira e complemente se necessário.`,
        });
      }
    } catch (err: any) {
      const msg = err?.response?.data?.detail || 'Não foi possível consultar este CNPJ na ReceitaWS no momento. Você pode preencher manualmente ou tentar novamente.';
      setCnpjFeedback({ type: 'err', text: msg });
    } finally {
      setCnpjLoading(false);
    }
  };

  const handleLookupCep = async (rawCep: string, prefix: 'end' | 'loc') => {
    const clean = only(rawCep, /\D/g);
    if (clean.length !== 8) return;
    setCepLoading(true);
    try {
      const res = await axios.get(`https://viacep.com.br/ws/${clean}/json/`);
      if (res.data && !res.data.erro) {
        if (prefix === 'end') {
          setForm(prev => ({
            ...prev,
            end_log: res.data.logradouro || prev.end_log,
            end_bairro: res.data.bairro || prev.end_bairro,
            end_mun: res.data.localidade || prev.end_mun,
            end_uf: res.data.uf || prev.end_uf,
          }));
        } else {
          setForm(prev => ({
            ...prev,
            loc_end: [res.data.logradouro, res.data.bairro].filter(Boolean).join(', ') || prev.loc_end,
            loc_mun: res.data.localidade || prev.loc_mun,
            loc_uf: res.data.uf || prev.loc_uf,
          }));
        }
      }
    } catch {
      // Ignore ViaCEP network error
    } finally {
      setCepLoading(false);
    }
  };

  const handleFileUpload = async (docKey: string, docLabel: string, file: File | null) => {
    if (!file || !token) return;
    setUploadingDocKey(docKey);
    try {
      const fd = new FormData();
      fd.append('doc_key', docKey);
      fd.append('doc_label', docLabel);
      fd.append('file', file);
      const res = await publicApi.post(`/sales-budgets/public/ficha-cadastral/${token}/upload`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      const uploaded: AttachmentItem = res.data;
      setAttachments(prev => {
        const filtered = docKey === 'outros' ? prev : prev.filter(a => a.doc_key !== docKey);
        return [...filtered, uploaded];
      });
      setForm(prev => ({
        ...prev,
        documentos_marcados: { ...(prev.documentos_marcados || {}), [docKey]: true },
      }));
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Erro ao enviar arquivo. Verifique se o formato é PDF, JPG ou PNG (máx. 15 MB).');
    } finally {
      setUploadingDocKey(null);
    }
  };

  const isPf = form.tipo === 'PF';
  const entColetiva = ['Condomínio', 'Associação', 'Cooperativa'].includes(form.pj_ent);

  const labelContratoSocial =
    form.pj_ent === 'Condomínio'
      ? 'Convenção de condomínio registrada no Registro de Imóveis'
      : form.pj_ent === 'Associação'
      ? 'Estatuto social registrado no Registro Civil de Pessoas Jurídicas'
      : form.pj_ent === 'Cooperativa'
      ? 'Estatuto social arquivado na Junta Comercial'
      : 'Contrato social e última alteração (ou consolidação), estatuto ou ato constitutivo';

  const labelAtaEleicao =
    form.pj_ent === 'Condomínio'
      ? 'Ata da assembleia que elegeu o síndico, registrada em cartório (Registro de Títulos e Documentos)'
      : form.pj_ent === 'Associação'
      ? 'Ata de eleição da diretoria, registrada no Registro Civil de Pessoas Jurídicas'
      : form.pj_ent === 'Cooperativa'
      ? 'Ata de eleição da diretoria ou do conselho de administração, arquivada na Junta Comercial'
      : 'Ata de eleição do representante, registrada (obrigatória para condomínios, associações e cooperativas)';

  const validarFormulario = (): string[] => {
    const errs: string[] = [];

    if (isPf) {
      if (!form.pf_nome?.trim()) errs.push('Nome completo: obrigatório');
      if (!form.pf_cpf?.trim()) errs.push('CPF: obrigatório');
      else if (!cpfOk(form.pf_cpf)) errs.push('CPF: inválido');
      if (!form.pf_doc_tipo) errs.push('Tipo de documento: obrigatório');
      if (!form.pf_nasc) errs.push('Data de nascimento: obrigatório');
      else {
        const n = new Date(form.pf_nasc + 'T12:00');
        const h = new Date();
        let idade = h.getFullYear() - n.getFullYear();
        if (h < new Date(h.getFullYear(), n.getMonth(), n.getDate())) idade--;
        if (isNaN(idade) || idade < 18) errs.push('Data de nascimento: o contratante deve ter 18 anos ou mais');
      }
      if (!form.pf_nac?.trim()) errs.push('Nacionalidade: obrigatório');
      if (!form.pf_ec) errs.push('Estado civil: obrigatório');
      if (!form.pf_prof?.trim()) errs.push('Profissão: obrigatório');

      if (form.pf_tem_proc) {
        if (!form.proc_nome?.trim()) errs.push('Nome do procurador: obrigatório');
        if (!cpfOk(form.proc_cpf)) errs.push('CPF do procurador: inválido ou obrigatório');
        if (!emailOk(form.proc_email)) errs.push('E-mail do procurador: inválido ou obrigatório');
        if (!telOk(form.proc_cel)) errs.push('Celular do procurador: incompleto ou obrigatório');
        if (!form.proc_inst?.trim()) errs.push('Procuração e poderes: obrigatório');
      }
    } else {
      if (!form.pj_razao?.trim()) errs.push('Razão social: obrigatório');
      if (!form.pj_cnpj?.trim()) errs.push('CNPJ: obrigatório');
      else if (!cnpjOk(form.pj_cnpj)) errs.push('CNPJ: inválido');
      if (!form.pj_ent) errs.push('Tipo de entidade: obrigatório');
      if (!form.pj_regime) errs.push('Regime tributário: obrigatório');

      if (!form.rep_nome?.trim()) errs.push('Nome do representante legal: obrigatório');
      if (!cpfOk(form.rep_cpf)) errs.push('CPF do representante legal: inválido ou obrigatório');
      if (!form.rep_cargo?.trim()) errs.push('Cargo do representante: obrigatório');
      if (!form.rep_poderes) errs.push('Fundamento dos poderes: obrigatório');
      if (!emailOk(form.rep_email)) errs.push('E-mail do representante: inválido ou obrigatório');
      if (!telOk(form.rep_cel)) errs.push('Celular do representante: incompleto ou obrigatório');

      if (form.tem_sig2) {
        if (!form.sig2_nome?.trim()) errs.push('Nome do 2º representante: obrigatório');
        if (!cpfOk(form.sig2_cpf)) errs.push('CPF do 2º representante: inválido ou obrigatório');
        if (!form.sig2_cargo?.trim()) errs.push('Cargo do 2º representante: obrigatório');
        if (!emailOk(form.sig2_email)) errs.push('E-mail do 2º representante: inválido ou obrigatório');
        if (!telOk(form.sig2_cel)) errs.push('Celular do 2º representante: incompleto ou obrigatório');
      }
    }

    if (!cepOk(form.end_cep)) errs.push('CEP: obrigatório (8 dígitos)');
    if (!form.end_log?.trim()) errs.push('Logradouro: obrigatório');
    if (!form.end_num?.trim()) errs.push('Número: obrigatório');
    if (!form.end_bairro?.trim()) errs.push('Bairro: obrigatório');
    if (!form.end_mun?.trim()) errs.push('Município: obrigatório');
    if (!UFS.includes(String(form.end_uf || '').toUpperCase())) errs.push('UF: inválida');

    if (isPf) {
      if (!telOk(form.pf_cel)) errs.push('Celular / WhatsApp: obrigatório');
      if (!emailOk(form.pf_email)) errs.push('E-mail para assinatura: obrigatório');
    } else {
      if (!form.pj_fin_nome?.trim()) errs.push('Responsável financeiro (nome): obrigatório');
      if (!telOk(form.pj_fin_tel)) errs.push('Responsável financeiro (telefone): obrigatório e válido');
    }

    if (!emailOk(form.email_fin)) errs.push('E-mail para notas fiscais e boletos: inválido ou obrigatório');
    if (!emailOk(form.email_not)) errs.push('E-mail para comunicações sobre o contrato: inválido ou obrigatório');

    if (!form.local_igual) {
      if (!cepOk(form.loc_cep)) errs.push('CEP do local monitorado: obrigatório');
      if (!form.loc_end?.trim()) errs.push('Endereço do local monitorado: obrigatório');
      if (!form.loc_mun?.trim()) errs.push('Município do local monitorado: obrigatório');
      if (!UFS.includes(String(form.loc_uf || '').toUpperCase())) errs.push('UF do local monitorado: inválida');
    }

    if (!form.loc_tipo) errs.push('Tipo de imóvel: obrigatório');
    if (!form.loc_resp_nome?.trim()) errs.push('Responsável no local (nome): obrigatório');
    if (!telOk(form.loc_resp_cel)) errs.push('Responsável no local (celular): obrigatório e válido');
    if (!form.loc_net) errs.push('Internet no local: obrigatório');

    const contatosValidos = (form.contatos || []).filter(
      (c: ContatoAcionamento) => c.nome?.trim() && telOk(c.celular) && c.vinculo?.trim()
    );
    if (contatosValidos.length < MIN_CONTATOS) {
      errs.push(`Contatos para acionamento da Central: preencha no mínimo ${MIN_CONTATOS} contatos completos (nome, celular e vínculo)`);
    }

    const cienciaOk = form.ciencia?.a && form.ciencia?.b && form.ciencia?.c;
    if (!cienciaOk) errs.push('Ciência das condições do contrato: marque todos os itens (a, b e c)');

    const declOk = form.declaracoes?.ver && form.declaracoes?.cont && form.declaracoes?.cred && form.declaracoes?.lgpd;
    if (!declOk) errs.push('Declarações e LGPD: marque as quatro declarações obrigatórias');

    return errs;
  };

  const handleConfirmAndSubmit = async (andPrint: boolean = false) => {
    const errs = validarFormulario();
    setErrosValidacao(errs);
    if (errs.length > 0) {
      window.scrollTo({ top: document.body.scrollHeight, behavior: 'smooth' });
      return;
    }

    setSubmitting(true);
    try {
      const payload = {
        ...form,
        pj_fin: !isPf
          ? [form.pj_fin_nome?.trim(), form.pj_fin_tel?.trim()].filter(Boolean).join(' — ')
          : form.pj_fin,
        loc_resp: [form.loc_resp_nome?.trim(), form.loc_resp_cel?.trim()].filter(Boolean).join(' — '),
      };
      await publicApi.post(`/sales-budgets/public/ficha-cadastral/${token}/submit`, payload);
      setSubmitSuccess(true);
      if (andPrint) {
        setTimeout(() => {
          window.print();
          setTimeout(() => {
            loadFicha();
          }, 800);
        }, 300);
      } else {
        await loadFicha();
      }
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Erro ao salvar a Ficha Cadastral. Verifique os campos informados.');
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div style={{ minHeight: '100vh', background: '#E9ECF4', display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: '"Segoe UI", Arial, sans-serif' }}>
        <div style={{ background: '#fff', padding: '32px 40px', borderRadius: 12, boxShadow: '0 4px 20px rgba(40,50,112,.12)', textAlign: 'center' }}>
          <h3 style={{ margin: 0, color: '#283270' }}>Carregando Ficha de Cadastro de Cliente...</h3>
        </div>
      </div>
    );
  }

  if (loadError) {
    return (
      <div style={{ minHeight: '100vh', background: '#E9ECF4', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 20, fontFamily: '"Segoe UI", Arial, sans-serif' }}>
        <div style={{ maxWidth: 520, background: '#fff', padding: 32, borderRadius: 12, boxShadow: '0 4px 20px rgba(40,50,112,.12)', textAlign: 'center', borderTop: '5px solid #B42318' }}>
          <h2 style={{ margin: '0 0 12px', color: '#B42318' }}>Link Indisponível</h2>
          <p style={{ color: '#3A4157', fontSize: 15 }}>{loadError}</p>
        </div>
      </div>
    );
  }

  if (lockedInfo) {
    const isApproved = lockedInfo.status === 'APROVADO';
    const submittedFmt = lockedInfo.submitted_at
      ? new Date(lockedInfo.submitted_at).toLocaleString('pt-BR')
      : null;
    const approvedFmt = lockedInfo.approved_at
      ? new Date(lockedInfo.approved_at).toLocaleString('pt-BR')
      : null;

    return (
      <div
        style={{
          minHeight: '100vh',
          background: '#E9ECF4',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '24px 16px',
          fontFamily: '"Segoe UI", Arial, sans-serif',
        }}
      >
        <div
          style={{
            maxWidth: 640,
            width: '100%',
            background: '#ffffff',
            borderRadius: 12,
            boxShadow: '0 6px 24px rgba(40,50,112,.14)',
            overflow: 'hidden',
            borderTop: `6px solid ${isApproved ? '#0F766E' : '#283270'}`,
          }}
        >
          <div style={{ background: '#283270', color: '#ffffff', padding: '20px 28px' }}>
            <h2 style={{ margin: 0, fontSize: 20 }}>
              {isApproved
                ? '✓ Ficha Cadastral Aprovada e Homologada'
                : '🔒 Ficha Cadastral Recebida e Protegida'}
            </h2>
            <p style={{ margin: '6px 0 0', fontSize: 13, opacity: 0.9 }}>
              {lockedInfo.company_nome}
              {lockedInfo.numero_orcamento ? ` · Proposta Nº ${lockedInfo.numero_orcamento}` : ''}
            </p>
          </div>

          <div style={{ padding: '26px 28px', color: '#1F2433', fontSize: 14, lineHeight: 1.6 }}>
            <p style={{ marginTop: 0 }}>
              Confirmamos o recebimento seguro da sua <strong>Ficha Cadastral</strong> e dos documentos anexados em nosso servidor oficial.
            </p>

            <div
              style={{
                background: '#F8FAFC',
                border: '1px solid #DCE1F0',
                borderRadius: 8,
                padding: '14px 18px',
                margin: '18px 0',
                fontSize: 13,
              }}
            >
              {lockedInfo.customer_summary && (
                <p style={{ margin: '4px 0' }}>
                  <strong>Titular / Empresa:</strong> {lockedInfo.customer_summary}
                </p>
              )}
              {lockedInfo.numero_orcamento && (
                <p style={{ margin: '4px 0' }}>
                  <strong>Proposta Comercial:</strong> {lockedInfo.numero_orcamento}
                </p>
              )}
              {lockedInfo.vendedor_nome && (
                <p style={{ margin: '4px 0' }}>
                  <strong>Consultor Responsável:</strong> {lockedInfo.vendedor_nome}
                </p>
              )}
              <p style={{ margin: '4px 0' }}>
                <strong>Documentos Recebidos:</strong> {lockedInfo.attachments_count || 0} arquivo(s)
              </p>
              {submittedFmt && (
                <p style={{ margin: '4px 0' }}>
                  <strong>Protocolo de Envio:</strong> {submittedFmt}
                </p>
              )}
              {isApproved && approvedFmt && (
                <p style={{ margin: '4px 0', color: '#0F766E', fontWeight: 600 }}>
                  <strong>Análise Concluída em:</strong> {approvedFmt}
                </p>
              )}
            </div>

            <div
              style={{
                background: '#EFF6FF',
                border: '1px solid #BFDBFE',
                borderRadius: 8,
                padding: '12px 16px',
                fontSize: 12.5,
                color: '#1E3A8A',
              }}
            >
              <strong>Proteção de Dados (LGPD):</strong> Para resguardar suas informações pessoais e documentos societários, este link foi automaticamente lacrado após o envio e não exibe mais os dados preenchidos. Caso nossa equipe de Análise Cadastral necessite de algum complemento, este link será reaberto e você será avisado.
            </div>
          </div>
        </div>
      </div>
    );
  }

  const pfDocs = [
    { key: 'd_pf_id', label: 'Documento com foto e CPF (CIN, RG ou CNH)', req: true },
    { key: 'd_pf_res', label: 'Comprovante de residência recente (até 90 dias)', req: true },
    { key: 'd_pf_loc', label: 'Comprovante de endereço do local monitorado (se diferente do residencial)', req: !form.local_igual },
    { key: 'd_pf_proc', label: 'Procuração (se assinar por procurador)', req: Boolean(form.pf_tem_proc) },
  ];

  const pjDocs = [
    { key: 'd_pj_cnpj', label: 'Cartão CNPJ atualizado', req: true },
    { key: 'd_pj_cs', label: labelContratoSocial, req: true },
    { key: 'd_pj_id', label: 'Documento com foto do representante legal', req: true },
    { key: 'd_pj_ata', label: labelAtaEleicao, req: entColetiva || form.rep_poderes === 'Ata de eleição' },
    { key: 'd_pj_proc', label: 'Procuração (se o signatário assinar por procuração)', req: form.rep_poderes === 'Procuração' },
    { key: 'd_pj_loc', label: 'Comprovante de endereço do local monitorado', req: true },
  ];

  const activeDocs = isPf ? pfDocs : pjDocs;
  const hoje = new Date().toLocaleDateString('pt-BR');

  return (
    <div className="ficha-stelseg-root">
      <style>{`
        .ficha-stelseg-root {
          --azul:#283270; --azul-claro:#DCE1F0; --fundo:#F2F4FA; --borda:#B9BFD3; --erro:#B42318; --texto:#1F2433;
          background:#E9ECF4; color:var(--texto); font-family:"Gill Sans Nova","Gill Sans","Gill Sans MT","Segoe UI",Calibri,Arial,sans-serif;
          font-size:12pt; line-height:1.45; min-height:100vh; padding:24px 12px 60px;
        }
        .ficha-stelseg-root * { box-sizing: border-box; }
        .ficha-stelseg-root .wrap { max-width:920px; margin:0 auto; background:#fff; border-radius:10px; box-shadow:0 2px 14px rgba(40,50,112,.12); overflow:hidden; }
        .ficha-stelseg-root header.top { background:var(--azul); color:#fff; padding:18px 28px; display:flex; align-items:center; gap:20px; }
        .ficha-stelseg-root header.top .lg { background:#fff; border-radius:8px; padding:8px 12px; flex:0 0 auto; }
        .ficha-stelseg-root header.top .lg svg { height:46px; width:auto; display:block; }
        .ficha-stelseg-root header.top h1 { margin:0; font-size:17pt; letter-spacing:.3px; font-weight:bold; }
        .ficha-stelseg-root header.top p { margin:4px 0 0; font-size:10pt; opacity:.85; }
        .ficha-stelseg-root .intro { padding:18px 28px; background:var(--fundo); border-bottom:1px solid var(--borda); font-size:11pt; }
        .ficha-stelseg-root .intro ol { margin:6px 0 0 18px; padding:0; list-style:decimal; }
        .ficha-stelseg-root .form-body { padding:8px 28px 28px; }
        .ficha-stelseg-root fieldset { border:1px solid var(--borda); border-radius:8px; margin:22px 0 0; padding:0 18px 16px; }
        .ficha-stelseg-root legend { background:var(--azul); color:#fff; padding:5px 12px; border-radius:5px; font-weight:bold; font-size:11.5pt; }
        .ficha-stelseg-root .grid { display:grid; grid-template-columns:repeat(4,1fr); gap:12px 14px; margin-top:12px; }
        .ficha-stelseg-root .s1{grid-column:span 1}.ficha-stelseg-root .s2{grid-column:span 2}.ficha-stelseg-root .s3{grid-column:span 3}.ficha-stelseg-root .s4{grid-column:span 4}
        @media (max-width:700px){
          .ficha-stelseg-root .grid{grid-template-columns:1fr}
          .ficha-stelseg-root .s1,.ficha-stelseg-root .s2,.ficha-stelseg-root .s3,.ficha-stelseg-root .s4{grid-column:span 1}
          .ficha-stelseg-root .form-body,.ficha-stelseg-root .intro{padding-left:14px;padding-right:14px}
        }
        .ficha-stelseg-root label.f { display:flex; flex-direction:column; font-size:9.5pt; font-weight:bold; color:#3A4157; gap:4px; }
        .ficha-stelseg-root label.f .req { color:var(--erro); }
        .ficha-stelseg-root input[type=text], .ficha-stelseg-root input[type=email], .ficha-stelseg-root input[type=tel], .ficha-stelseg-root input[type=date], .ficha-stelseg-root select, .ficha-stelseg-root textarea {
          font:inherit; font-weight:normal; font-size:11.5pt; padding:7px 9px; border:1px solid var(--borda); border-radius:5px; width:100%; background:#fff; color:var(--texto);
        }
        .ficha-stelseg-root input:focus, .ficha-stelseg-root select:focus, .ficha-stelseg-root textarea:focus { outline:2px solid #6F7BC0; border-color:#6F7BC0; }
        .ficha-stelseg-root .note { margin-top:12px; padding:9px 12px; background:var(--fundo); border-left:4px solid var(--azul); font-size:10pt; font-style:italic; }
        .ficha-stelseg-root .red { color:#B42318; border-left-color:#B42318; background:#FFF5F4; font-style:normal; font-weight:bold; }
        .ficha-stelseg-root .ok-banner { color:#065F46; border-left:4px solid #059669; background:#ECFDF5; padding:12px 16px; border-radius:6px; margin-top:14px; font-size:10.5pt; }
        .ficha-stelseg-root .choice { display:flex; flex-wrap:wrap; gap:8px 18px; font-weight:normal; font-size:11.5pt; color:var(--texto); }
        .ficha-stelseg-root .choice label { display:flex; align-items:center; gap:6px; cursor:pointer; }
        .ficha-stelseg-root .tipo { display:flex; gap:14px; margin-top:12px; }
        .ficha-stelseg-root .tipo label { flex:1; border:2px solid var(--borda); border-radius:8px; padding:12px; cursor:pointer; font-weight:bold; display:flex; gap:8px; align-items:center; }
        .ficha-stelseg-root .tipo label.active { border-color:var(--azul); background:var(--fundo); color:var(--azul); }
        .ficha-stelseg-root table.rows { width:100%; border-collapse:collapse; margin-top:12px; font-size:10.5pt; }
        .ficha-stelseg-root table.rows th { background:var(--azul-claro); text-align:left; padding:6px; font-size:9.5pt; }
        .ficha-stelseg-root table.rows td { padding:4px; border-bottom:1px solid #E3E6EF; vertical-align:top; }
        .ficha-stelseg-root table.rows td.n { width:34px; text-align:center; font-weight:bold; padding-top:10px; }
        .ficha-stelseg-root .btn-sec { background:#fff; border:1px solid var(--azul); color:var(--azul); padding:6px 12px; font-size:10pt; margin-top:10px; border-radius:6px; cursor:pointer; font-weight:600; }
        .ficha-stelseg-root .btn-pri { background:var(--azul); color:#fff; border:none; padding:12px 22px; font-weight:bold; font-size:11.5pt; border-radius:6px; cursor:pointer; }
        .ficha-stelseg-root .btn-pri:hover { background:#1D255A; }
        .ficha-stelseg-root .btn-pri:disabled { opacity:0.6; cursor:not-allowed; }
        .ficha-stelseg-root .chk { display:flex; gap:10px; align-items:flex-start; margin-top:12px; font-size:11pt; text-align:justify; cursor:pointer; }
        .ficha-stelseg-root .chk input { margin-top:4px; transform:scale(1.15); flex:0 0 auto; }
        .ficha-stelseg-root input[readonly], .ficha-stelseg-root input:disabled {
          background:#EEF1F8; color:#4A536B; border-color:#CBD2E3; cursor:not-allowed; font-weight:600;
        }
        .ficha-stelseg-root #doc { display:none; }
        @media print {
          @page { size:A4; margin:11mm 13mm 11mm 13mm; }
          .ficha-stelseg-root { background:#fff!important; padding:0!important; min-height:auto!important; font-size:9.5pt; line-height:1.3; }
          .ficha-stelseg-root .wrap, .ficha-stelseg-root footer.ft { display:none!important; }
          .ficha-stelseg-root #doc { display:block!important; }
        }
        .ficha-stelseg-root #doc h1 { font-size:13pt; color:var(--azul); text-align:center; margin:0; }
        .ficha-stelseg-root #doc .sub { text-align:center; font-size:8.5pt; color:#555; margin:2px 0 8px; }
        .ficha-stelseg-root #doc h2 { font-size:10pt; background:var(--azul); color:#fff; padding:3px 8px; margin:9px 0 0; -webkit-print-color-adjust:exact; print-color-adjust:exact; break-after:avoid; page-break-after:avoid; }
        .ficha-stelseg-root #doc table { width:100%; border-collapse:collapse; font-size:9pt; break-inside:auto; }
        .ficha-stelseg-root #doc tr { break-inside:avoid; page-break-inside:avoid; }
        .ficha-stelseg-root #doc td, .ficha-stelseg-root #doc th { border:1px solid #8C8C8C; padding:3px 6px; vertical-align:top; }
        .ficha-stelseg-root #doc td.k { width:31%; background:#F2F4FA; font-weight:bold; font-size:8.5pt; color:#333; -webkit-print-color-adjust:exact; print-color-adjust:exact; }
        .ficha-stelseg-root #doc th { background:#DCE1F0; font-size:8.5pt; text-align:left; -webkit-print-color-adjust:exact; print-color-adjust:exact; }
        .ficha-stelseg-root #doc p { text-align:justify; font-size:9pt; margin:4px 0; }
        .ficha-stelseg-root #doc .ass { margin-top:26px; padding-top:10px; text-align:center; font-size:9.5pt; break-inside:avoid; page-break-inside:avoid; }
        .ficha-stelseg-root #doc .ass .linha { border-top:1px solid #000; width:65%; margin:0 auto 4px; }
      `}</style>

      <div className="wrap">
        <header className="top">
          <div className="lg">
            <svg className="logo" role="img" aria-label="STELSEG" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3096 1188">
              <path fill="#29356E" fillRule="evenodd" d="M395.0,1035.4C353.8,1033.1 288.8,1023.0 266.5,1015.5C201.6,993.8 154.0,948.8 129.4,886.3C123.3,871.0 122.0,865.8 116.0,833.5C106.9,785.0 105.0,764.4 105.0,711.4C105.0,654.0 107.2,631.1 118.5,572.7C125.6,536.3 136.8,509.2 155.5,483.5C189.9,436.3 234.6,408.1 293.5,396.3C354.0,384.3 385.6,381.3 442.8,382.3C492.3,383.2 518.3,386.3 576.5,398.1C619.3,406.8 667.1,437.7 696.4,475.4C724.9,512.0 736.3,544.6 746.9,620.0C760.4,715.4 749.5,839.8 722.3,899.5C696.9,955.5 644.3,1000.5 585.0,1017.3C566.0,1022.6 517.2,1030.8 487.0,1033.6C472.3,1035.0 409.4,1036.2 395.0,1035.4ZM2846.5,1034.9C2795.4,1029.7 2751.0,1005.5 2722.9,967.7C2710.6,951.2 2712.4,948.4 2746.6,931.2C2773.1,917.9 2773.2,917.9 2789.3,934.3C2804.6,949.9 2815.8,956.2 2838.9,962.3C2855.9,966.7 2882.4,966.9 2897.5,962.7C2931.0,953.4 2953.1,931.2 2961.7,898.2C2965.0,885.4 2965.9,869.7 2963.6,865.2C2959.5,857.3 2953.6,858.2 2937.5,869.0C2898.9,895.0 2843.3,902.1 2795.1,887.1C2735.0,868.4 2683.5,807.3 2673.6,743.0C2666.0,694.2 2673.9,647.2 2695.7,610.0C2750.3,517.0 2862.9,491.3 2948.2,552.4C2954.9,557.2 2961.4,561.0 2963.4,561.4C2970.5,562.7 2975.0,557.6 2975.0,548.1C2975.0,534.9 2979.3,527.8 2988.2,526.5C2990.6,526.1 3001.5,526.0 3012.5,526.2C3034.5,526.5 3036.8,527.1 3041.4,533.3C3043.5,536.1 3043.5,536.1 3043.8,704.8C3044.0,811.4 3043.7,878.3 3043.1,886.6C3037.3,962.2 2988.7,1017.8 2916.0,1031.9C2895.4,1035.9 2868.0,1037.1 2846.5,1034.9ZM1118.2,891.8C1077.9,886.8 1041.0,863.8 1018.0,829.3C1009.1,816.1 1007.0,811.3 1007.0,804.7C1007.0,799.9 1007.3,799.4 1011.8,795.1C1014.4,792.6 1019.9,788.6 1024.0,786.4C1054.3,769.7 1058.3,767.7 1062.7,767.2C1068.4,766.6 1073.0,768.8 1076.3,773.9C1085.6,788.3 1088.9,792.6 1095.4,799.1C1111.3,814.9 1130.3,822.0 1149.6,819.1C1170.0,816.1 1185.4,801.4 1185.2,785.0C1185.1,765.0 1166.7,749.9 1119.5,731.0C1066.7,709.9 1039.1,685.0 1030.0,650.4C1017.4,602.3 1038.2,557.2 1083.2,535.1C1112.9,520.6 1145.4,518.4 1181.0,528.7C1209.4,536.9 1244.0,563.5 1244.0,577.2C1244.0,583.3 1242.1,585.9 1224.9,601.9C1200.3,625.0 1200.3,625.0 1181.0,610.0C1154.5,589.4 1118.3,592.1 1107.0,615.5C1098.0,634.0 1115.8,652.3 1159.5,669.5C1208.5,688.8 1220.7,695.1 1235.3,709.0C1255.9,728.5 1265.0,750.2 1265.0,780.2C1265.0,825.9 1241.8,862.8 1200.6,882.0C1180.4,891.5 1147.2,895.5 1118.2,891.8ZM1447.0,892.0C1396.6,888.1 1358.5,860.2 1344.6,817.0C1336.5,792.0 1336.1,786.2 1335.8,693.5C1335.5,615.5 1335.5,615.5 1333.0,610.5C1329.0,602.5 1325.0,601.0 1307.5,601.0C1291.2,601.0 1286.2,599.4 1282.5,593.0C1279.4,587.5 1279.4,539.6 1282.6,535.3C1287.0,529.5 1290.0,528.6 1307.5,527.9C1324.3,527.3 1327.1,526.7 1330.7,522.9C1335.1,518.1 1335.3,516.3 1335.4,479.0C1335.5,443.5 1335.5,443.5 1338.0,439.2C1341.0,433.8 1350.7,426.4 1372.0,413.0C1381.1,407.3 1392.3,400.2 1396.9,397.3C1409.6,389.3 1414.7,388.6 1418.6,394.5C1420.1,396.8 1420.3,402.5 1420.4,455.8C1420.5,534.7 1415.5,527.3 1469.7,528.0C1518.6,528.7 1515.4,526.1 1515.8,563.8C1516.2,602.8 1518.5,601.0 1470.5,601.0C1434.4,601.0 1431.4,601.4 1426.4,606.4C1421.0,611.8 1421.0,611.6 1421.0,691.0C1421.0,769.1 1421.4,777.4 1425.9,790.4C1433.9,813.3 1454.9,823.1 1484.8,817.7C1501.7,814.7 1505.9,818.1 1511.5,839.5C1513.0,845.0 1515.5,853.7 1517.1,858.8C1523.1,877.7 1519.6,884.1 1500.5,888.9C1484.8,892.8 1469.6,893.7 1447.0,892.0ZM2132.5,891.4C2099.6,886.3 2074.4,873.4 2051.3,849.8C2035.2,833.3 2024.7,815.8 2024.6,805.1C2024.5,798.8 2024.5,798.8 2029.6,794.1C2032.5,791.5 2039.9,786.8 2047.1,783.1C2053.9,779.6 2062.4,775.0 2066.0,773.0C2082.7,763.4 2087.9,765.0 2098.8,782.8C2114.9,809.0 2141.8,823.3 2167.3,819.1C2198.6,814.0 2212.1,784.1 2192.5,763.1C2183.3,753.3 2163.5,742.0 2136.4,731.1C2083.2,709.8 2057.1,686.4 2046.4,650.5C2043.2,639.8 2042.0,618.6 2043.9,607.7C2050.7,568.3 2081.3,536.9 2122.7,526.6C2168.5,515.1 2218.2,528.2 2250.1,560.0C2264.8,574.6 2264.5,579.4 2248.2,595.2C2217.8,625.0 2217.3,625.1 2199.1,611.2C2175.0,592.8 2146.8,590.9 2130.1,606.5C2118.2,617.6 2119.3,634.1 2132.7,646.0C2142.6,654.8 2161.2,664.4 2183.8,672.6C2245.2,694.9 2272.1,719.0 2279.6,758.7C2282.1,772.1 2281.1,798.0 2277.6,811.5C2268.1,847.9 2237.7,878.5 2201.5,888.0C2181.9,893.1 2152.9,894.6 2132.5,891.4ZM2451.5,891.9C2405.3,888.2 2362.9,864.5 2336.6,827.7C2330.3,818.9 2319.4,799.8 2316.9,793.0C2300.7,750.4 2296.3,708.6 2303.6,666.4C2314.9,600.7 2357.8,548.3 2415.0,530.2C2456.7,517.0 2505.9,519.7 2542.9,537.1C2593.6,561.0 2627.6,611.6 2635.9,675.5C2637.7,689.3 2637.8,723.0 2636.0,726.4C2633.9,730.4 2630.0,733.1 2624.9,734.0C2622.5,734.5 2572.1,734.9 2512.8,734.9C2402.6,735.0 2401.0,735.1 2396.6,738.9C2390.4,744.3 2390.7,751.9 2397.8,767.8C2413.0,801.9 2439.1,819.1 2476.0,819.2C2508.5,819.3 2531.8,807.3 2553.5,779.0C2563.9,765.5 2568.3,765.0 2591.8,774.0C2600.4,777.3 2610.5,781.2 2614.2,782.6C2626.8,787.4 2630.3,795.6 2624.4,806.6C2604.7,843.6 2572.7,871.1 2534.1,884.0C2514.8,890.5 2478.0,894.0 2451.5,891.9ZM1673.0,890.0C1607.8,878.2 1560.3,830.5 1542.1,758.5C1536.9,737.8 1535.5,692.5 1539.3,669.5C1552.8,588.9 1608.6,532.2 1683.0,523.5C1769.2,513.4 1836.5,555.4 1863.4,636.0C1871.3,659.7 1874.5,682.3 1873.8,709.2C1873.5,725.4 1872.3,728.7 1866.0,732.5C1862.5,734.5 1860.9,734.5 1750.5,735.0C1642.1,735.5 1638.4,735.6 1635.3,737.4C1627.9,741.9 1627.1,751.2 1632.9,765.1C1643.6,790.9 1664.7,810.2 1689.0,816.8C1700.2,819.8 1729.0,819.2 1740.3,815.7C1760.1,809.6 1774.4,798.9 1790.4,778.3C1799.8,766.2 1805.9,765.5 1827.5,773.8C1834.7,776.5 1843.9,780.0 1848.0,781.5C1868.2,789.1 1868.4,798.7 1849.0,825.5C1823.8,860.3 1794.3,879.7 1752.9,888.6C1735.8,892.3 1690.0,893.1 1673.0,890.0ZM1924.9,886.1C1920.2,884.6 1917.2,881.9 1915.6,878.0C1914.3,874.6 1914.1,847.4 1913.8,633.3C1913.5,392.6 1913.5,392.5 1915.5,389.0C1919.8,381.8 1920.9,381.5 1954.0,381.2C1970.2,381.0 1985.0,381.2 1986.8,381.5C1991.3,382.3 1996.8,387.4 1997.9,391.8C1998.5,394.1 1999.0,486.9 1999.1,635.6C1999.4,872.6 1999.3,875.7 1997.4,879.1C1993.4,886.1 1991.2,886.5 1957.5,886.7C1941.0,886.8 1926.3,886.5 1924.9,886.1ZM514.7,849.9C516.7,848.7 519.0,845.7 520.7,842.2C523.5,836.5 523.5,836.5 523.8,742.8C524.0,649.2 524.0,649.2 521.6,637.8C515.4,608.2 499.4,586.3 473.2,571.4C415.9,538.6 342.6,576.3 333.0,643.5C330.6,660.6 332.4,691.3 336.5,703.0C342.7,720.6 350.5,728.4 420.9,787.5C432.7,797.4 446.2,808.9 451.0,813.0C465.8,825.9 488.5,845.0 492.2,847.6C500.1,853.3 507.9,854.1 514.7,849.9ZM2873.2,813.6C2912.1,805.9 2942.5,778.6 2954.8,740.0C2978.5,665.9 2916.6,589.0 2842.5,600.3C2772.4,611.1 2732.6,690.1 2764.4,755.5C2784.7,797.2 2830.9,821.8 2873.2,813.6ZM1772.1,666.0C1784.4,662.6 1784.3,649.2 1771.7,630.2C1740.3,583.1 1674.0,583.7 1642.6,631.4C1632.6,646.6 1630.6,652.7 1633.3,659.3C1636.7,667.3 1633.4,667.0 1705.0,667.0C1743.8,667.0 1769.9,666.6 1772.1,666.0ZM2538.0,665.5C2548.6,660.0 2547.5,649.0 2534.5,629.4C2515.9,601.5 2484.4,589.6 2451.6,598.0C2432.5,602.9 2417.5,614.1 2405.0,632.7C2393.8,649.5 2393.2,661.1 2403.4,665.6C2408.2,667.7 2533.9,667.6 2538.0,665.5ZM147.6,381.5C145.1,378.9 144.8,374.1 145.3,345.7C145.8,314.8 146.8,307.2 153.6,279.0C183.7,154.1 298.7,63.7 427.5,63.6C512.8,63.5 591.4,101.2 647.6,169.0C666.2,191.5 688.1,230.5 694.5,252.5C695.4,255.8 698.0,264.1 700.1,270.9C706.8,291.8 711.0,325.7 711.0,358.7C711.0,377.3 710.4,380.5 706.5,382.0C703.0,383.3 699.7,381.8 685.0,372.2C672.3,363.7 658.0,356.1 641.7,349.0C625.9,342.1 624.3,340.0 621.0,321.8C610.8,265.2 584.8,222.4 540.6,189.5C501.3,160.3 453.4,148.2 402.1,154.5C334.4,162.9 272.7,211.6 247.1,276.9C240.6,293.6 239.5,297.4 236.5,315.7C232.6,338.9 230.4,342.6 216.2,348.5C202.0,354.5 183.9,364.2 170.1,373.4C155.0,383.4 151.0,384.8 147.6,381.5Z"/>
            </svg>
          </div>
          <div>
            <h1>FICHA DE CADASTRO DE CLIENTE</h1>
            <p>STELSEG Tecnologia em Monitoramento Ltda. · CNPJ 43.294.119/0001-27 · Formulário FC-CLI · Versão VF · 19/11/2026</p>
          </div>
        </header>

        <div className="intro">
          <strong>Como preencher:</strong>
          <ol>
            <li>Escolha se o cadastro é de pessoa física ou de pessoa jurídica e preencha/valide os campos. Os itens marcados com <span style={{ color: '#B42318' }}>*</span> são obrigatórios.</li>
            <li>Na seção de <strong>Documentos</strong>, marque cada documento e utilize o botão <strong>“Anexar arquivo”</strong> para enviá-los diretamente nesta página.</li>
            <li>Ao final, clique em <strong>“Confirmar e Enviar Ficha”</strong> para atualizar seus dados automaticamente no sistema e abrir a tela de impressão / geração do PDF.</li>
          </ol>

          {rejectionReason && (
            <div style={{ marginTop: 12, padding: '12px 14px', borderRadius: 8, background: '#FFF1F2', border: '1px solid #FECDD3', color: '#9F1239' }}>
              <strong>⚠ Ajuste solicitado pela Análise Cadastral:</strong> {rejectionReason}
              <div style={{ fontSize: 12, marginTop: 4, color: '#881337' }}>
                Revise os campos ou anexe o(s) documento(s) pendente(s) abaixo e clique em <strong>“Confirmar e Enviar Ficha”</strong> novamente.
              </div>
            </div>
          )}

          {hasExistingCustomer ? (
            <div className="ok-banner">
              <strong>✓ Cadastro localizado:</strong> Carregamos abaixo os dados que já constam em nossa base. Por favor, revise todas as informações, altere o que for necessário, complete os dados do local/contatos e confirme no botão ao final da página.
            </div>
          ) : (
            <div className="note" style={{ marginTop: 10 }}>
              <strong>Dica para Pessoa Jurídica (CNPJ):</strong> Ao digitar o CNPJ no item 1 e clicar em <em>“Buscar Dados do CNPJ”</em>, preenchemos automaticamente os dados cadastrais da Receita Federal para agilizar seu preenchimento (você poderá editar qualquer campo se necessário).
            </div>
          )}
        </div>

        <div className="form-body">
          {/* 0. Tipo */}
          <fieldset>
            <legend>Tipo de cadastro</legend>
            <div className="tipo">
              <label className={isPf ? 'active' : ''}>
                <input
                  type="radio"
                  name="tipo"
                  value="PF"
                  checked={isPf}
                  onChange={() => setField('tipo', 'PF')}
                />
                <span>Pessoa física</span>
              </label>
              <label className={!isPf ? 'active' : ''}>
                <input
                  type="radio"
                  name="tipo"
                  value="PJ"
                  checked={!isPf}
                  onChange={() => setField('tipo', 'PJ')}
                />
                <span>Pessoa jurídica (empresa, condomínio, associação)</span>
              </label>
            </div>
            <div className="grid">
              <label className="f s2">
                Nº da proposta comercial
                <input
                  type="text"
                  value={form.proposta || ''}
                  readOnly
                  tabIndex={-1}
                  title="Campo informativo preenchido automaticamente pela proposta"
                />
              </label>
              <label className="f s2">
                Consultor / vendedor que atendeu
                <input
                  type="text"
                  value={form.vendedor || ''}
                  readOnly
                  tabIndex={-1}
                  title="Campo informativo preenchido automaticamente pela proposta"
                />
              </label>
            </div>
          </fieldset>

          {/* 1. Dados PF ou PJ */}
          {isPf ? (
            <fieldset>
              <legend>1. Seus dados</legend>
              <div className="grid">
                <label className="f s3">
                  <span>Nome completo, conforme o documento <span className="req">*</span></span>
                  <input type="text" value={form.pf_nome || ''} onChange={e => setField('pf_nome', e.target.value)} />
                </label>
                <label className="f s1">
                  Nome social (se houver)
                  <input type="text" value={form.pf_nome_social || ''} onChange={e => setField('pf_nome_social', e.target.value)} />
                </label>
                <label className="f s1">
                  <span>CPF <span className="req">*</span></span>
                  <input type="text" value={form.pf_cpf || ''} onChange={e => setField('pf_cpf', e.target.value, 'cpf')} inputMode="numeric" placeholder="000.000.000-00" />
                </label>
                <label className="f s1">
                  <span>Tipo de documento <span className="req">*</span></span>
                  <select value={form.pf_doc_tipo || ''} onChange={e => setField('pf_doc_tipo', e.target.value)}>
                    <option value="">Selecione</option>
                    <option value="CIN (nova carteira de identidade)">CIN (nova carteira de identidade)</option>
                    <option value="RG">RG</option>
                    <option value="CNH">CNH</option>
                  </select>
                </label>
                <label className="f s1">
                  Nº do RG e órgão emissor
                  <input type="text" value={form.pf_rg || ''} onChange={e => setField('pf_rg', e.target.value)} placeholder="Na CIN, o número é o CPF" />
                </label>
                <label className="f s1">
                  <span>Data de nascimento <span className="req">*</span></span>
                  <input type="date" value={form.pf_nasc || ''} onChange={e => setField('pf_nasc', e.target.value)} />
                </label>
                <label className="f s1">
                  <span>Nacionalidade <span className="req">*</span></span>
                  <input type="text" value={form.pf_nac || ''} onChange={e => setField('pf_nac', e.target.value)} />
                </label>
                <label className="f s1">
                  <span>Estado civil <span className="req">*</span></span>
                  <select value={form.pf_ec || ''} onChange={e => setField('pf_ec', e.target.value)}>
                    <option value="">Selecione</option>
                    <option value="Solteiro(a)">Solteiro(a)</option>
                    <option value="Casado(a)">Casado(a)</option>
                    <option value="União estável">União estável</option>
                    <option value="Divorciado(a)">Divorciado(a)</option>
                    <option value="Viúvo(a)">Viúvo(a)</option>
                  </select>
                </label>
                <label className="f s2">
                  <span>Profissão <span className="req">*</span></span>
                  <input type="text" value={form.pf_prof || ''} onChange={e => setField('pf_prof', e.target.value)} />
                </label>
              </div>
              <div className="note">
                O contratante deve ser maior de 18 anos e plenamente capaz (arts. 3º a 5º e 104, I, do Código Civil). Se outra pessoa for assinar por você, preencha o item 2.
              </div>
            </fieldset>
          ) : (
            <fieldset>
              <legend>1. Dados da empresa</legend>
              <div className="grid">
                <label className="f s2">
                  <span>CNPJ <span className="req">*</span></span>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <input
                      type="text"
                      value={form.pj_cnpj || ''}
                      placeholder="00.000.000/0000-00"
                      onChange={e => {
                        const formatted = masks.cnpj(e.target.value);
                        const raw = only(formatted, /[^0-9A-Z]/g);
                        if (lastConsultedCnpj && raw !== lastConsultedCnpj) {
                          setLastConsultedCnpj('');
                          setCnpjFeedback(null);
                          setForm(prev => ({
                            ...prev,
                            ...getEmptyPjDependentFields(),
                            pj_cnpj: formatted,
                          }));
                        } else {
                          setField('pj_cnpj', formatted);
                        }
                        if (raw.length === 14 && cnpjOk(formatted)) {
                          handleLookupCnpj(raw);
                        }
                      }}
                    />
                    <button
                      type="button"
                      className="btn-sec"
                      style={{ marginTop: 0, whiteSpace: 'nowrap' }}
                      onClick={() => handleLookupCnpj()}
                      disabled={cnpjLoading}
                    >
                      {cnpjLoading ? 'Buscando...' : 'Buscar CNPJ'}
                    </button>
                  </div>
                  {cnpjFeedback && (
                    <span
                      style={{
                        fontSize: '9pt',
                        fontWeight: 600,
                        color: cnpjFeedback.type === 'ok' ? '#065F46' : '#B42318',
                        marginTop: 2,
                      }}
                    >
                      {cnpjFeedback.text}
                    </span>
                  )}
                </label>
                <label className="f s2">
                  <span>Razão social, conforme o cartão CNPJ <span className="req">*</span></span>
                  <input type="text" value={form.pj_razao || ''} onChange={e => setField('pj_razao', e.target.value)} />
                </label>
                <label className="f s2">
                  Nome fantasia
                  <input type="text" value={form.pj_fantasia || ''} onChange={e => setField('pj_fantasia', e.target.value)} />
                </label>
                <label className="f s1">
                  Inscrição Estadual
                  <input type="text" value={form.pj_ie || ''} onChange={e => setField('pj_ie', e.target.value)} placeholder='ou "Isento"' />
                </label>
                <label className="f s1">
                  Inscrição Municipal
                  <input type="text" value={form.pj_im || ''} onChange={e => setField('pj_im', e.target.value)} />
                </label>
                <label className="f s1">
                  Data de abertura
                  <input type="date" value={form.pj_abertura || ''} onChange={e => setField('pj_abertura', e.target.value)} />
                </label>
                <label className="f s3">
                  Atividade principal (CNAE: código e descrição)
                  <input type="text" value={form.pj_cnae || ''} onChange={e => setField('pj_cnae', e.target.value)} />
                </label>
                <label className="f s2">
                  <span>Tipo de entidade <span className="req">*</span></span>
                  <select value={form.pj_ent || ''} onChange={e => setField('pj_ent', e.target.value)}>
                    <option value="">Selecione</option>
                    <option value="Sociedade empresária (Ltda., S.A.) ou sociedade unipessoal">Sociedade empresária (Ltda., S.A.) ou sociedade unipessoal</option>
                    <option value="Empresário individual / MEI">Empresário individual / MEI</option>
                    <option value="Condomínio">Condomínio</option>
                    <option value="Associação">Associação</option>
                    <option value="Cooperativa">Cooperativa</option>
                    <option value="Órgão público">Órgão público</option>
                    <option value="Outra">Outra</option>
                  </select>
                </label>
                <label className="f s2">
                  <span>Regime tributário <span className="req">*</span></span>
                  <select value={form.pj_regime || ''} onChange={e => setField('pj_regime', e.target.value)}>
                    <option value="">Selecione</option>
                    <option value="Simples Nacional">Simples Nacional</option>
                    <option value="MEI">MEI</option>
                    <option value="Lucro Presumido">Lucro Presumido</option>
                    <option value="Lucro Real">Lucro Real</option>
                    <option value="Imune / Isenta">Imune / Isenta</option>
                    <option value="Órgão público">Órgão público</option>
                  </select>
                </label>
              </div>
              <div className="note">
                O regime tributário define como IBS e CBS aparecem nas notas fiscais e se a sua empresa poderá aproveitar créditos a partir de 2027 (Lei Complementar nº 214/2025).
              </div>
            </fieldset>
          )}

          {/* 2. Signatário */}
          {isPf ? (
            <fieldset>
              <legend>2. Procurador (somente se outra pessoa assinar por você)</legend>
              <div className="choice" style={{ marginTop: 12 }}>
                <label>
                  <input
                    type="checkbox"
                    checked={Boolean(form.pf_tem_proc)}
                    onChange={e => setField('pf_tem_proc', e.target.checked)}
                  />
                  O contrato será assinado por procurador
                </label>
              </div>
              {form.pf_tem_proc && (
                <div className="grid">
                  <label className="f s2">
                    <span>Nome completo do procurador <span className="req">*</span></span>
                    <input type="text" value={form.proc_nome || ''} onChange={e => setField('proc_nome', e.target.value)} />
                  </label>
                  <label className="f s1">
                    <span>CPF <span className="req">*</span></span>
                    <input type="text" value={form.proc_cpf || ''} onChange={e => setField('proc_cpf', e.target.value, 'cpf')} inputMode="numeric" />
                  </label>
                  <label className="f s1">
                    Documento de identidade
                    <input type="text" value={form.proc_doc || ''} onChange={e => setField('proc_doc', e.target.value)} />
                  </label>
                  <label className="f s2">
                    <span>E-mail para assinatura eletrônica via Clicksign <span className="req">*</span></span>
                    <input type="email" value={form.proc_email || ''} onChange={e => setField('proc_email', e.target.value)} />
                  </label>
                  <label className="f s2">
                    <span>Celular / WhatsApp <span className="req">*</span></span>
                    <input type="tel" value={form.proc_cel || ''} onChange={e => setField('proc_cel', e.target.value, 'tel')} />
                  </label>
                  <label className="f s4">
                    <span>Procuração (cartório, livro, folha e data, ou forma de assinatura) e poderes para contratar <span className="req">*</span></span>
                    <input type="text" value={form.proc_inst || ''} onChange={e => setField('proc_inst', e.target.value)} />
                  </label>
                </div>
              )}
            </fieldset>
          ) : (
            <fieldset>
              <legend>2. Representante legal (quem assina o contrato)</legend>
              <div className="grid">
                <label className="f s2">
                  <span>Nome completo <span className="req">*</span></span>
                  <input type="text" value={form.rep_nome || ''} onChange={e => setField('rep_nome', e.target.value)} />
                </label>
                <label className="f s1">
                  <span>CPF <span className="req">*</span></span>
                  <input type="text" value={form.rep_cpf || ''} onChange={e => setField('rep_cpf', e.target.value, 'cpf')} inputMode="numeric" />
                </label>
                <label className="f s1">
                  <span>Cargo <span className="req">*</span></span>
                  <input type="text" value={form.rep_cargo || ''} onChange={e => setField('rep_cargo', e.target.value)} />
                </label>
                <label className="f s4">
                  <span>De onde vêm os poderes para assinar <span className="req">*</span></span>
                  <select value={form.rep_poderes || ''} onChange={e => setField('rep_poderes', e.target.value)}>
                    <option value="">Selecione</option>
                    <option value="Contrato social / estatuto">Contrato social / estatuto</option>
                    <option value="Procuração">Procuração</option>
                    <option value="Ata de eleição">Ata de eleição (síndico, presidente, diretor)</option>
                  </select>
                </label>
                <label className="f s2">
                  <span>E-mail para assinatura eletrônica via Clicksign <span className="req">*</span></span>
                  <input type="email" value={form.rep_email || ''} onChange={e => setField('rep_email', e.target.value)} />
                </label>
                <label className="f s2">
                  <span>Celular / WhatsApp <span className="req">*</span></span>
                  <input type="tel" value={form.rep_cel || ''} onChange={e => setField('rep_cel', e.target.value, 'tel')} />
                </label>
              </div>
              <div className="choice" style={{ marginTop: 14 }}>
                <label>
                  <input
                    type="checkbox"
                    checked={Boolean(form.tem_sig2)}
                    onChange={e => setField('tem_sig2', e.target.checked)}
                  />
                  O contrato social exige assinatura de mais de um representante
                </label>
              </div>
              {form.tem_sig2 && (
                <div className="grid">
                  <label className="f s2">
                    <span>Nome do 2º representante <span className="req">*</span></span>
                    <input type="text" value={form.sig2_nome || ''} onChange={e => setField('sig2_nome', e.target.value)} />
                  </label>
                  <label className="f s1">
                    <span>CPF <span className="req">*</span></span>
                    <input type="text" value={form.sig2_cpf || ''} onChange={e => setField('sig2_cpf', e.target.value, 'cpf')} inputMode="numeric" />
                  </label>
                  <label className="f s1">
                    <span>Cargo <span className="req">*</span></span>
                    <input type="text" value={form.sig2_cargo || ''} onChange={e => setField('sig2_cargo', e.target.value)} />
                  </label>
                  <label className="f s2">
                    <span>E-mail para assinatura eletrônica via Clicksign <span className="req">*</span></span>
                    <input type="email" value={form.sig2_email || ''} onChange={e => setField('sig2_email', e.target.value)} />
                  </label>
                  <label className="f s2">
                    <span>Celular / WhatsApp <span className="req">*</span></span>
                    <input type="tel" value={form.sig2_cel || ''} onChange={e => setField('sig2_cel', e.target.value, 'tel')} />
                  </label>
                </div>
              )}
            </fieldset>
          )}

          {/* 3. Endereço */}
          <fieldset>
            <legend>{isPf ? '3. Endereço residencial e contatos' : '3. Endereço da sede e contatos'}</legend>
            <div className="grid">
              <label className="f s1">
                <span>CEP <span className="req">*</span> {cepLoading && <small>(buscando...)</small>}</span>
                <input
                  type="text"
                  value={form.end_cep || ''}
                  onChange={e => {
                    const v = masks.cep(e.target.value);
                    setField('end_cep', v);
                    if (only(v, /\D/g).length === 8) handleLookupCep(v, 'end');
                  }}
                  inputMode="numeric"
                />
              </label>
              <label className="f s3">
                <span>Logradouro <span className="req">*</span></span>
                <input type="text" value={form.end_log || ''} onChange={e => setField('end_log', e.target.value)} />
              </label>
              <label className="f s1">
                <span>Número <span className="req">*</span></span>
                <input type="text" value={form.end_num || ''} onChange={e => setField('end_num', e.target.value)} />
              </label>
              <label className="f s1">
                Complemento / quadra / lote
                <input type="text" value={form.end_comp || ''} onChange={e => setField('end_comp', e.target.value)} />
              </label>
              <label className="f s2">
                <span>Bairro <span className="req">*</span></span>
                <input type="text" value={form.end_bairro || ''} onChange={e => setField('end_bairro', e.target.value)} />
              </label>
              <label className="f s3">
                <span>Município <span className="req">*</span></span>
                <input type="text" value={form.end_mun || ''} onChange={e => setField('end_mun', e.target.value)} />
              </label>
              <label className="f s1">
                <span>UF <span className="req">*</span></span>
                <input type="text" value={form.end_uf || ''} onChange={e => setField('end_uf', e.target.value, 'uf')} maxLength={2} />
              </label>

              {isPf ? (
                <>
                  <label className="f s2">
                    <span>Celular / WhatsApp (receberá o código de assinatura) <span className="req">*</span></span>
                    <input type="tel" value={form.pf_cel || ''} onChange={e => setField('pf_cel', e.target.value, 'tel')} />
                  </label>
                  <label className="f s2">
                    <span>E-mail para assinatura eletrônica via Clicksign <span className="req">*</span></span>
                    <input type="email" value={form.pf_email || ''} onChange={e => setField('pf_email', e.target.value)} />
                  </label>
                </>
              ) : (
                <>
                  <label className="f s1">
                    Telefone da empresa
                    <input type="tel" value={form.pj_tel || ''} onChange={e => setField('pj_tel', e.target.value, 'tel')} />
                  </label>
                  <label className="f s2">
                    <span>Responsável financeiro (nome) <span className="req">*</span></span>
                    <input type="text" value={form.pj_fin_nome || ''} onChange={e => setField('pj_fin_nome', e.target.value)} />
                  </label>
                  <label className="f s1">
                    <span>Responsável financeiro (telefone) <span className="req">*</span></span>
                    <input type="tel" value={form.pj_fin_tel || ''} onChange={e => setField('pj_fin_tel', e.target.value, 'tel')} />
                  </label>
                </>
              )}

              <label className="f s2">
                <span>E-mail para notas fiscais e boletos <span className="req">*</span></span>
                <input type="email" value={form.email_fin || ''} onChange={e => setField('email_fin', e.target.value)} />
              </label>
              <label className="f s2">
                <span>E-mail para comunicações sobre o contrato <span className="req">*</span></span>
                <input type="email" value={form.email_not || ''} onChange={e => setField('email_not', e.target.value)} />
              </label>
            </div>
            <div className="note red">
              A assinatura do contrato é feita pela plataforma Clicksign. Conforme o tipo de contrato, a STELSEG definirá um ou mais destes métodos de confirmação de identidade: código (token) enviado por e-mail, SMS ou WhatsApp; foto do documento oficial; selfie com documento. Informe celular e e-mail de uso pessoal do signatário: o link de assinatura e os códigos serão enviados para eles.
            </div>
          </fieldset>

          {/* 4. Local monitorado */}
          <fieldset>
            <legend>4. Local que será monitorado</legend>
            <div className="choice" style={{ marginTop: 12 }}>
              <label>
                <input
                  type="checkbox"
                  checked={Boolean(form.local_igual)}
                  onChange={e => setField('local_igual', e.target.checked)}
                />
                O local monitorado é o mesmo endereço do item 3
              </label>
            </div>
            {!form.local_igual && (
              <div className="grid">
                <label className="f s1">
                  <span>CEP <span className="req">*</span></span>
                  <input
                    type="text"
                    value={form.loc_cep || ''}
                    onChange={e => {
                      const v = masks.cep(e.target.value);
                      setField('loc_cep', v);
                      if (only(v, /\D/g).length === 8) handleLookupCep(v, 'loc');
                    }}
                    inputMode="numeric"
                  />
                </label>
                <label className="f s3">
                  <span>Endereço completo (rua, número, complemento, bairro) <span className="req">*</span></span>
                  <input type="text" value={form.loc_end || ''} onChange={e => setField('loc_end', e.target.value)} />
                </label>
                <label className="f s3">
                  <span>Município <span className="req">*</span></span>
                  <input type="text" value={form.loc_mun || ''} onChange={e => setField('loc_mun', e.target.value)} />
                </label>
                <label className="f s1">
                  <span>UF <span className="req">*</span></span>
                  <input type="text" value={form.loc_uf || ''} onChange={e => setField('loc_uf', e.target.value, 'uf')} maxLength={2} />
                </label>
              </div>
            )}
            <div className="grid">
              <label className="f s2">
                <span>Tipo de imóvel <span className="req">*</span></span>
                <select value={form.loc_tipo || ''} onChange={e => setField('loc_tipo', e.target.value)}>
                  <option value="">Selecione</option>
                  <option value="Casa">Casa</option>
                  <option value="Apartamento">Apartamento</option>
                  <option value="Chácara / área rural">Chácara / área rural</option>
                  <option value="Comercial">Comercial</option>
                  <option value="Industrial">Industrial</option>
                  <option value="Condomínio">Condomínio</option>
                  <option value="Outro">Outro</option>
                </select>
              </label>
              <label className="f s2">
                Ponto de referência
                <input type="text" value={form.loc_ref || ''} onChange={e => setField('loc_ref', e.target.value)} />
              </label>
              <label className="f s2">
                <span>Responsável no local (nome) <span className="req">*</span></span>
                <input type="text" value={form.loc_resp_nome || ''} onChange={e => setField('loc_resp_nome', e.target.value)} />
              </label>
              <label className="f s2">
                <span>Responsável no local (celular) <span className="req">*</span></span>
                <input type="tel" value={form.loc_resp_cel || ''} onChange={e => setField('loc_resp_cel', e.target.value, 'tel')} />
              </label>
              <label className="f s2">
                Horário de funcionamento / ocupação
                <input type="text" value={form.loc_hor || ''} onChange={e => setField('loc_hor', e.target.value)} placeholder="Ex.: seg. a sex., 8h às 18h" />
              </label>
              <label className="f s2">
                <span>Internet no local <span className="req">*</span></span>
                <select value={form.loc_net || ''} onChange={e => setField('loc_net', e.target.value)}>
                  <option value="">Selecione</option>
                  <option value="Fibra">Fibra</option>
                  <option value="Rádio">Rádio</option>
                  <option value="4G / 5G">4G / 5G</option>
                  <option value="Não possui">Não possui</option>
                </select>
              </label>
            </div>
          </fieldset>

          {/* 5. Contatos */}
          <fieldset>
            <legend>5. Pessoas que a Central deve acionar em caso de ocorrência</legend>
            <div className="note red">Informe no mínimo 2 pessoas (recomendamos 3), na ordem em que devem ser chamadas.</div>
            <div className="note red">Não escreva senhas neste formulário. A senha de cada contato será cadastrada pela Central de Monitoramento por telefone, diretamente com você.</div>
            <table className="rows">
              <thead>
                <tr>
                  <th>Ordem</th>
                  <th>Nome</th>
                  <th>Celular</th>
                  <th>Vínculo (cônjuge, gerente, vizinho…)</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {(form.contatos || []).map((c: ContatoAcionamento, idx: number) => (
                  <tr key={idx}>
                    <td className="n">{idx + 1}</td>
                    <td>
                      <input
                        type="text"
                        placeholder="Nome completo"
                        value={c.nome}
                        onChange={e => {
                          const arr = [...form.contatos];
                          arr[idx] = { ...arr[idx], nome: e.target.value };
                          setField('contatos', arr);
                        }}
                      />
                    </td>
                    <td>
                      <input
                        type="tel"
                        placeholder="(65) 99999-9999"
                        value={c.celular}
                        onChange={e => {
                          const arr = [...form.contatos];
                          arr[idx] = { ...arr[idx], celular: masks.tel(e.target.value) };
                          setField('contatos', arr);
                        }}
                      />
                    </td>
                    <td>
                      <input
                        type="text"
                        placeholder="Vínculo"
                        value={c.vinculo}
                        onChange={e => {
                          const arr = [...form.contatos];
                          arr[idx] = { ...arr[idx], vinculo: e.target.value };
                          setField('contatos', arr);
                        }}
                      />
                    </td>
                    <td>
                      {form.contatos.length > MIN_CONTATOS && (
                        <button
                          type="button"
                          onClick={() => {
                            const arr = form.contatos.filter((_: any, i: number) => i !== idx);
                            setField('contatos', arr);
                          }}
                          style={{ background: 'none', border: 'none', color: '#B42318', fontSize: '14pt', cursor: 'pointer' }}
                        >
                          ×
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {(form.contatos || []).length < MAX_CONTATOS && (
              <button
                type="button"
                className="btn-sec"
                onClick={() => setField('contatos', [...(form.contatos || []), { nome: '', celular: '', vinculo: '' }])}
              >
                + Adicionar contato
              </button>
            )}
          </fieldset>

          {/* 6. Unidades (PJ) */}
          {!isPf && (
            <fieldset>
              <legend>6. Outras unidades a monitorar (se houver)</legend>
              <div className="note">Preencha só se o contrato abranger mais de uma unidade, além do local do item 4.</div>
              <table className="rows">
                <thead>
                  <tr>
                    <th>Nº</th>
                    <th>CNPJ da unidade</th>
                    <th>Endereço completo</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {(form.unidades || []).map((u: UnidadeAdicional, idx: number) => (
                    <tr key={idx}>
                      <td className="n">{idx + 1}</td>
                      <td>
                        <input
                          type="text"
                          placeholder="00.000.000/0000-00"
                          value={u.cnpj}
                          onChange={e => {
                            const arr = [...form.unidades];
                            arr[idx] = { ...arr[idx], cnpj: masks.cnpj(e.target.value) };
                            setField('unidades', arr);
                          }}
                        />
                      </td>
                      <td>
                        <input
                          type="text"
                          placeholder="Endereço completo, município/UF, CEP"
                          value={u.endereco}
                          onChange={e => {
                            const arr = [...form.unidades];
                            arr[idx] = { ...arr[idx], endereco: e.target.value };
                            setField('unidades', arr);
                          }}
                        />
                      </td>
                      <td>
                        <button
                          type="button"
                          onClick={() => setField('unidades', form.unidades.filter((_: any, i: number) => i !== idx))}
                          style={{ background: 'none', border: 'none', color: '#B42318', fontSize: '14pt', cursor: 'pointer' }}
                        >
                          ×
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {(form.unidades || []).length < MAX_UNIDADES && (
                <button
                  type="button"
                  className="btn-sec"
                  onClick={() => setField('unidades', [...(form.unidades || []), { cnpj: '', endereco: '' }])}
                >
                  + Adicionar unidade
                </button>
              )}
            </fieldset>
          )}

          {/* 7. Documentos com Upload Direto na Página */}
          <fieldset>
            <legend>{isPf ? '6' : '7'}. Documentos que vou enviar junto com esta ficha (Upload Direto)</legend>
            <div className="note red">
              Anexe os documentos diretamente abaixo (PDF, JPG ou PNG). Os itens marcados com * são obrigatórios para emissão do contrato.
            </div>
            <div style={{ marginTop: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
              {activeDocs.map(doc => {
                const attached = attachments.find(a => a.doc_key === doc.key);
                const isChecked = Boolean(form.documentos_marcados?.[doc.key] || attached);
                const isUploading = uploadingDocKey === doc.key;

                return (
                  <div
                    key={doc.key}
                    style={{
                      padding: '10px 14px',
                      border: `1px solid ${attached ? '#059669' : '#B9BFD3'}`,
                      background: attached ? '#ECFDF5' : '#F9FAFC',
                      borderRadius: 8,
                      display: 'flex',
                      flexWrap: 'wrap',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                    }}
                  >
                    <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', flex: '1 1 320px', fontSize: '11pt' }}>
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={e =>
                          setForm(prev => ({
                            ...prev,
                            documentos_marcados: { ...(prev.documentos_marcados || {}), [doc.key]: e.target.checked },
                          }))
                        }
                      />
                      <span>
                        {doc.label} {doc.req && <span style={{ color: '#B42318', fontWeight: 'bold' }}>*</span>}
                      </span>
                    </label>

                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      {attached && (
                        <a
                          href={attached.file_url}
                          target="_blank"
                          rel="noreferrer"
                          style={{ fontSize: '9.5pt', color: '#065F46', fontWeight: 'bold', textDecoration: 'underline' }}
                        >
                          ✓ {attached.file_name}
                        </a>
                      )}
                      <label
                        className="btn-sec"
                        style={{ marginTop: 0, display: 'inline-block', background: '#fff' }}
                      >
                        {isUploading ? 'Enviando...' : attached ? 'Substituir Arquivo' : '📎 Anexar Arquivo'}
                        <input
                          type="file"
                          accept=".pdf,.jpg,.jpeg,.png,.webp"
                          style={{ display: 'none' }}
                          disabled={isUploading}
                          onChange={e => handleFileUpload(doc.key, doc.label, e.target.files?.[0] || null)}
                        />
                      </label>
                    </div>
                  </div>
                );
              })}
            </div>
          </fieldset>

          {/* 8. Ciência */}
          <fieldset>
            <legend>{isPf ? '7' : '8'}. Ciência das condições do contrato</legend>
            <p style={{ fontSize: '11pt', margin: '12px 0 0' }}>
              Antes de aceitar a proposta, fui informado(a) pelo consultor de que (marque cada item):
            </p>
            <label className="chk">
              <input
                type="checkbox"
                checked={Boolean(form.ciencia?.a)}
                onChange={e => setField('ciencia', { ...(form.ciencia || {}), a: e.target.checked })}
              />
              <span>
                (a) a mensalidade é cobrada por mês vencido, ou seja, cada boleto refere-se ao mês anterior ao do vencimento. A primeira mensalidade pode ser cobrada de forma proporcional aos dias de monitoramento, conforme a data de ativação;
              </span>
            </label>
            <label className="chk">
              <input
                type="checkbox"
                checked={Boolean(form.ciencia?.b)}
                onChange={e => setField('ciencia', { ...(form.ciencia || {}), b: e.target.checked })}
              />
              <span>
                (b) com mais de 10 (dez) dias corridos de atraso, o monitoramento é suspenso automaticamente, sem aviso prévio, e a STELSEG não responde por ocorrências durante a suspensão;
              </span>
            </label>
            <label className="chk">
              <input
                type="checkbox"
                checked={Boolean(form.ciencia?.c)}
                onChange={e => setField('ciencia', { ...(form.ciencia || {}), c: e.target.checked })}
              />
              <span>
                (c) os equipamentos e bens da STELSEG instalados no local continuam sendo da STELSEG e devem ser devolvidos ao final do contrato;
              </span>
            </label>
          </fieldset>

          {/* 9. Declarações e LGPD */}
          <fieldset>
            <legend>{isPf ? '8' : '9'}. Declarações e proteção de dados pessoais (LGPD)</legend>
            <label className="chk">
              <input
                type="checkbox"
                checked={Boolean(form.declaracoes?.ver)}
                onChange={e => setField('declaracoes', { ...(form.declaracoes || {}), ver: e.target.checked })}
              />
              <span>Declaro que as informações desta ficha são verdadeiras e completas e que comunicarei à STELSEG qualquer alteração.</span>
            </label>
            <label className="chk">
              <input
                type="checkbox"
                checked={Boolean(form.declaracoes?.cont)}
                onChange={e => setField('declaracoes', { ...(form.declaracoes || {}), cont: e.target.checked })}
              />
              <span>Declaro que informei as pessoas indicadas no item 5 e que elas concordaram com o uso dos seus nomes e telefones, exclusivamente para acionamento pela Central de Monitoramento.</span>
            </label>
            <label className="chk">
              <input
                type="checkbox"
                checked={Boolean(form.declaracoes?.cred)}
                onChange={e => setField('declaracoes', { ...(form.declaracoes || {}), cred: e.target.checked })}
              />
              <span>
                Autorizo a STELSEG Tecnologia em Monitoramento Ltda. a consultar, antes e durante o contrato, para análise cadastral e de crédito, os dados do contratante e do signatário em birôs de proteção ao crédito (como Serasa, SPC e Boa Vista), cartórios de protesto, tribunais e órgãos públicos, inclusive o histórico de crédito (Lei nº 12.414/2011, art. 4º, IV, “b”). Estou ciente de que débito vencido e não pago poderá ser incluído nesses cadastros, após a comunicação prévia exigida em lei, e levado a protesto.
              </span>
            </label>
            <label className="chk">
              <input
                type="checkbox"
                checked={Boolean(form.declaracoes?.lgpd)}
                onChange={e => setField('declaracoes', { ...(form.declaracoes || {}), lgpd: e.target.checked })}
              />
              <span>Li e estou ciente do tratamento de dados pessoais descrito abaixo.</span>
            </label>
            <div className="note" style={{ fontStyle: 'normal' }}>
              <p style={{ margin: '0 0 6px' }}>
                A STELSEG Tecnologia em Monitoramento Ltda., como controladora, tratará os dados pessoais desta ficha para: (a) análise cadastral e de crédito, inclusive por consulta a birôs de proteção ao crédito (art. 7º, X, da Lei nº 13.709/2018 – LGPD); (b) elaboração, assinatura eletrônica e execução do contrato e operação da Central de Monitoramento (art. 7º, V, da LGPD); e (c) cumprimento de obrigações legais, regulatórias e fiscais (art. 7º, II, da LGPD).
              </p>
              {isPf && (
                <p style={{ margin: '0 0 6px' }}>
                  A imagem do rosto (selfie) colhida pela plataforma de assinatura eletrônica, quando exigida, é dado pessoal sensível e será usada exclusivamente para identificar e autenticar o signatário e prevenir fraudes (art. 11, II, “g”, da LGPD), com acesso restrito.
                </p>
              )}
              <p style={{ margin: 0 }}>
                Os dados poderão ser compartilhados com a STELMAT Teleinformática Ltda., empresa do mesmo grupo, exclusivamente para faturamento de equipamentos vendidos, e com a plataforma de assinatura eletrônica. Os dados serão mantidos durante a vigência do contrato e pelos prazos legais de guarda. O titular pode exercer os direitos do art. 18 da LGPD pelo e-mail {EMAIL_CONTRATOS}.
              </p>
            </div>
          </fieldset>

          {errosValidacao.length > 0 && (
            <div style={{ marginTop: 18, padding: '12px 16px', border: '1px solid #B42318', background: '#FFF5F4', borderRadius: 6, color: '#B42318', fontSize: '10.5pt' }}>
              <strong>Corrija os itens abaixo antes de confirmar o envio:</strong>
              <ul style={{ margin: '6px 0 0 18px', padding: 0 }}>
                {errosValidacao.map((e, i) => (
                  <li key={i}>{e}</li>
                ))}
              </ul>
            </div>
          )}

          {submitSuccess && (
            <div className="ok-banner" style={{ marginTop: 20, fontSize: '11.5pt' }}>
              <strong>✅ Ficha Cadastral enviada e atualizada com sucesso!</strong>
              <p style={{ margin: '6px 0 0' }}>
                Seus dados cadastrais e os documentos anexados já foram recebidos pelo nosso sistema e vinculados à Proposta <strong>{form.proposta}</strong>.
              </p>
            </div>
          )}

          <div style={{ marginTop: 26, display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
            <button
              type="button"
              className="btn-pri"
              disabled={submitting}
              onClick={() => handleConfirmAndSubmit(true)}
            >
              {submitting ? 'Enviando dados...' : 'Confirmar e Enviar Ficha'}
            </button>
          </div>
        </div>
      </div>

      <footer className="ft" style={{ textAlign: 'center', fontSize: '9pt', color: '#6B7186', padding: '18px 0 24px' }}>
        STELSEG Tecnologia em Monitoramento Ltda. · CNPJ 43.294.119/0001-27 · Cuiabá/MT
      </footer>

      {/* Documento A4 formatado para impressão */}
      <div id="doc">
        <h1>FICHA DE CADASTRO DE CLIENTE – PESSOA {isPf ? 'FÍSICA' : 'JURÍDICA'}</h1>
        <div className="sub">STELSEG Tecnologia em Monitoramento Ltda. · CNPJ 43.294.119/0001-27 · {VERSAO}</div>
        <table>
          <tbody>
            <tr><td className="k">Proposta comercial nº</td><td>{form.proposta || '—'}</td></tr>
            <tr><td className="k">Consultor</td><td>{form.vendedor || '—'}</td></tr>
            <tr><td className="k">Data de preenchimento</td><td>{hoje}</td></tr>
          </tbody>
        </table>

        {isPf ? (
          <>
            <h2>1. Dados do contratante</h2>
            <table>
              <tbody>
                <tr><td className="k">Nome completo</td><td>{form.pf_nome || '—'}</td></tr>
                <tr><td className="k">CPF</td><td>{form.pf_cpf || '—'}</td></tr>
                <tr><td className="k">Documento de identidade</td><td>{form.pf_doc_tipo} {form.pf_rg ? `– ${form.pf_rg}` : ''}</td></tr>
                <tr><td className="k">Data de nascimento</td><td>{form.pf_nasc || '—'}</td></tr>
                <tr><td className="k">Estado civil / Profissão</td><td>{form.pf_ec} · {form.pf_prof}</td></tr>
              </tbody>
            </table>
          </>
        ) : (
          <>
            <h2>1. Dados da empresa</h2>
            <table>
              <tbody>
                <tr><td className="k">Razão social</td><td>{form.pj_razao || '—'}</td></tr>
                <tr><td className="k">CNPJ</td><td>{form.pj_cnpj || '—'}</td></tr>
                <tr><td className="k">Nome fantasia</td><td>{form.pj_fantasia || '—'}</td></tr>
                <tr><td className="k">IE / IM</td><td>{form.pj_ie || '—'} / {form.pj_im || '—'}</td></tr>
                <tr><td className="k">CNAE principal</td><td>{form.pj_cnae || '—'}</td></tr>
                <tr><td className="k">Tipo de entidade / Regime</td><td>{form.pj_ent} · {form.pj_regime}</td></tr>
              </tbody>
            </table>
            <h2>2. Representante legal</h2>
            <table>
              <tbody>
                <tr><td className="k">Nome</td><td>{form.rep_nome || '—'}</td></tr>
                <tr><td className="k">CPF / Cargo</td><td>{form.rep_cpf} · {form.rep_cargo}</td></tr>
                <tr><td className="k">Fundamento dos poderes</td><td>{form.rep_poderes || '—'}</td></tr>
                <tr><td className="k">E-mail / Celular (Clicksign)</td><td>{form.rep_email} · {form.rep_cel}</td></tr>
              </tbody>
            </table>
          </>
        )}

        <h2>3. Endereço e contatos</h2>
        <table>
          <tbody>
            <tr>
              <td className="k">Endereço</td>
              <td>{`${form.end_log || ''}, nº ${form.end_num || ''}${form.end_comp ? `, ${form.end_comp}` : ''}, ${form.end_bairro || ''}, ${form.end_mun || ''}/${form.end_uf || ''}, CEP ${form.end_cep || ''}`}</td>
            </tr>
            <tr><td className="k">E-mail NF e boletos</td><td>{form.email_fin || '—'}</td></tr>
            <tr><td className="k">E-mail comunicações</td><td>{form.email_not || '—'}</td></tr>
          </tbody>
        </table>

        <h2>4. Local monitorado</h2>
        <table>
          <tbody>
            <tr><td className="k">Endereço</td><td>{form.local_igual ? 'O mesmo do item 3' : `${form.loc_end}, ${form.loc_mun}/${form.loc_uf}, CEP ${form.loc_cep}`}</td></tr>
            <tr><td className="k">Tipo de imóvel / Internet</td><td>{form.loc_tipo} · {form.loc_net}</td></tr>
            <tr><td className="k">Responsável no local</td><td>{[form.loc_resp_nome, form.loc_resp_cel].filter(Boolean).join(' — ') || form.loc_resp} ({form.loc_hor || '—'})</td></tr>
          </tbody>
        </table>

        <h2>5. Contatos para acionamento</h2>
        <table>
          <thead>
            <tr><th>Ordem</th><th>Nome</th><th>Celular</th><th>Vínculo</th></tr>
          </thead>
          <tbody>
            {(form.contatos || []).filter((c: ContatoAcionamento) => c.nome?.trim()).map((c: ContatoAcionamento, i: number) => (
              <tr key={i}>
                <td>{i + 1}</td>
                <td>{c.nome}</td>
                <td>{c.celular}</td>
                <td>{c.vinculo}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <div className="ass">
          <div className="linha"></div>
          <strong>{isPf ? form.pf_nome : form.rep_nome}</strong>
          <br />
          CPF {isPf ? form.pf_cpf : form.rep_cpf} · {isPf ? 'Contratante' : `${form.rep_cargo} – ${form.pj_razao}`}
        </div>
      </div>
    </div>
  );
}

export default PublicCustomerOnboardingPage;
