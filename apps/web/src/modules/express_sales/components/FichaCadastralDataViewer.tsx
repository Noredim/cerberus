import React, { useState } from 'react';
import {
  Building2,
  User,
  MapPin,
  ShieldCheck,
  PhoneCall,
  FileText,
  ExternalLink,
  CheckCircle2,
  XCircle,
  Printer,
  Loader2,
  Lock,
} from 'lucide-react';
import { Button } from '../../../components/ui/Button';
import { api, resolveMediaUrl } from '../../../services/api';

interface AttachmentItem {
  id: string;
  doc_key: string;
  doc_label: string;
  file_name: string;
  file_url: string;
  file_size?: number;
  uploaded_at?: string;
}

interface FichaCadastralDataViewerProps {
  data: Record<string, any>;
  attachments?: AttachmentItem[];
  submittedAt?: string | null;
  approvedAt?: string | null;
}

const FieldItem: React.FC<{ label: string; value?: React.ReactNode; span2?: boolean }> = ({
  label,
  value,
  span2 = false,
}) => {
  const display =
    value === undefined || value === null || (typeof value === 'string' && value.trim() === '')
      ? '—'
      : value;

  return (
    <div className={`space-y-0.5 ${span2 ? 'sm:col-span-2' : ''}`}>
      <p className="text-[11px] font-bold uppercase tracking-wider text-text-muted">{label}</p>
      <div className="text-sm font-medium text-text-primary break-words">{display}</div>
    </div>
  );
};

const BoolBadge: React.FC<{ ok?: boolean; label: string }> = ({ ok, label }) => (
  <div
    className={`flex items-start gap-2 p-2.5 rounded-lg border text-xs ${
      ok
        ? 'bg-emerald-500/10 border-emerald-500/25 text-emerald-800 dark:text-emerald-300'
        : 'bg-bg-deep border-border-subtle text-text-muted'
    }`}
  >
    {ok ? (
      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
    ) : (
      <XCircle className="w-4 h-4 text-rose-500 shrink-0 mt-0.5" />
    )}
    <span>{label}</span>
  </div>
);

function formatDateBr(raw?: string | null): string {
  if (!raw) return '—';
  if (/^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    const [y, m, d] = raw.split('-');
    return `${d}/${m}/${y}`;
  }
  return raw;
}

export const FichaCadastralDataViewer: React.FC<FichaCadastralDataViewerProps> = ({
  data,
  attachments = [],
  submittedAt,
  approvedAt,
}) => {
  const [openingAttId, setOpeningAttId] = useState<string | null>(null);

  const isPf = String(data?.tipo || '').toUpperCase() === 'PF';

  const handleOpenSecureAttachment = async (att: AttachmentItem) => {
    const rawUrl = att.file_url || '';
    if (!rawUrl) return;

    // Novos anexos protegidos via endpoint autenticado (Cofre Privado LGPD)
    if (rawUrl.startsWith('/sales-budgets/onboarding-attachments/')) {
      setOpeningAttId(att.id);
      try {
        const res = await api.get(rawUrl, { responseType: 'blob' });
        const contentType = res.headers['content-type'] || 'application/octet-stream';
        const blobUrl = window.URL.createObjectURL(new Blob([res.data], { type: contentType }));
        window.open(blobUrl, '_blank', 'noopener,noreferrer');
        setTimeout(() => window.URL.revokeObjectURL(blobUrl), 60000);
      } catch (err: any) {
        alert(err.response?.data?.detail || 'Não foi possível abrir o documento protegido.');
      } finally {
        setOpeningAttId(null);
      }
      return;
    }

    // Fallback retrocompatível para anexos antigos
    window.open(resolveMediaUrl(rawUrl), '_blank', 'noopener,noreferrer');
  };
  const contatos = Array.isArray(data?.contatos)
    ? data.contatos.filter((c: any) => c?.nome?.trim() || c?.celular?.trim())
    : [];
  const unidades = Array.isArray(data?.unidades)
    ? data.unidades.filter((u: any) => u?.cnpj?.trim() || u?.endereco?.trim())
    : [];

  const handlePrintFicha = () => {
    const win = window.open('', '_blank');
    if (!win) return;
    const hoje = submittedAt ? new Date(submittedAt).toLocaleDateString('pt-BR') : new Date().toLocaleDateString('pt-BR');
    const contatosRows = contatos
      .map(
        (c: any, idx: number) =>
          `<tr><td>${idx + 1}</td><td>${c.nome || '—'}</td><td>${c.celular || '—'}</td><td>${c.vinculo || '—'}</td></tr>`
      )
      .join('');

    win.document.write(`<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <title>Ficha Cadastral - ${data.proposta || ''}</title>
  <style>
    @page { size: A4; margin: 11mm 13mm; }
    body { font-family: "Segoe UI", Arial, sans-serif; color: #1F2433; font-size: 9.5pt; line-height: 1.32; margin: 0; padding: 14px; }
    h1 { font-size: 13pt; color: #283270; text-align: center; margin: 0; }
    .sub { text-align: center; font-size: 8.5pt; color: #555; margin: 2px 0 8px; }
    h2 { font-size: 10pt; background: #283270; color: #fff; padding: 3px 8px; margin: 9px 0 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; break-after: avoid; }
    table { width: 100%; border-collapse: collapse; font-size: 9pt; }
    tr { break-inside: avoid; page-break-inside: avoid; }
    td, th { border: 1px solid #8C8C8C; padding: 3px 6px; vertical-align: top; }
    td.k { width: 31%; background: #F2F4FA; font-weight: bold; font-size: 8.5pt; color: #333; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    th { background: #DCE1F0; font-size: 8.5pt; text-align: left; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .ass { margin-top: 26px; padding-top: 10px; text-align: center; font-size: 9.5pt; break-inside: avoid; page-break-inside: avoid; }
    .ass .linha { border-top: 1px solid #000; width: 65%; margin: 0 auto 4px; }
  </style>
</head>
<body>
  <h1>FICHA DE CADASTRO DE CLIENTE – PESSOA ${isPf ? 'FÍSICA' : 'JURÍDICA'}</h1>
  <div class="sub">STELSEG Tecnologia em Monitoramento Ltda. · Proposta ${data.proposta || '—'}</div>
  <table>
    <tr><td class="k">Proposta comercial nº</td><td>${data.proposta || '—'}</td></tr>
    <tr><td class="k">Consultor</td><td>${data.vendedor || '—'}</td></tr>
    <tr><td class="k">Data de preenchimento</td><td>${hoje}</td></tr>
  </table>
  ${
    isPf
      ? `
    <h2>1. Dados do contratante</h2>
    <table>
      <tr><td class="k">Nome completo</td><td>${data.pf_nome || '—'}</td></tr>
      <tr><td class="k">CPF</td><td>${data.pf_cpf || '—'}</td></tr>
      <tr><td class="k">Documento</td><td>${data.pf_doc_tipo || ''} ${data.pf_rg ? `– ${data.pf_rg}` : ''}</td></tr>
      <tr><td class="k">Data de nascimento</td><td>${formatDateBr(data.pf_nasc)}</td></tr>
      <tr><td class="k">Estado civil / Profissão</td><td>${data.pf_ec || '—'} · ${data.pf_prof || '—'}</td></tr>
      <tr><td class="k">Celular / E-mail</td><td>${data.pf_cel || '—'} · ${data.pf_email || '—'}</td></tr>
    </table>`
      : `
    <h2>1. Dados da empresa</h2>
    <table>
      <tr><td class="k">Razão social</td><td>${data.pj_razao || '—'}</td></tr>
      <tr><td class="k">CNPJ</td><td>${data.pj_cnpj || '—'}</td></tr>
      <tr><td class="k">Nome fantasia</td><td>${data.pj_fantasia || '—'}</td></tr>
      <tr><td class="k">IE / IM</td><td>${data.pj_ie || '—'} / ${data.pj_im || '—'}</td></tr>
      <tr><td class="k">Data de abertura / CNAE</td><td>${formatDateBr(data.pj_abertura)} · ${data.pj_cnae || '—'}</td></tr>
      <tr><td class="k">Tipo de entidade / Regime</td><td>${data.pj_ent || '—'} · ${data.pj_regime || '—'}</td></tr>
    </table>
    <h2>2. Representante legal</h2>
    <table>
      <tr><td class="k">Nome</td><td>${data.rep_nome || '—'}</td></tr>
      <tr><td class="k">CPF / Cargo</td><td>${data.rep_cpf || '—'} · ${data.rep_cargo || '—'}</td></tr>
      <tr><td class="k">Fundamento dos poderes</td><td>${data.rep_poderes || '—'}</td></tr>
      <tr><td class="k">E-mail / Celular (Clicksign)</td><td>${data.rep_email || '—'} · ${data.rep_cel || '—'}</td></tr>
    </table>`
  }
  <h2>3. Endereço e contatos</h2>
  <table>
    <tr><td class="k">Endereço</td><td>${data.end_log || ''}, nº ${data.end_num || ''}${data.end_comp ? `, ${data.end_comp}` : ''}, ${data.end_bairro || ''}, ${data.end_mun || ''}/${data.end_uf || ''}, CEP ${data.end_cep || ''}</td></tr>
    <tr><td class="k">Telefone / Contato Financeiro</td><td>${data.pj_tel || data.pf_cel || '—'} · ${[data.pj_fin_nome, data.pj_fin_tel].filter(Boolean).join(' — ') || data.pj_fin || '—'}</td></tr>
    <tr><td class="k">E-mail NF e boletos</td><td>${data.email_fin || '—'}</td></tr>
    <tr><td class="k">E-mail comunicações</td><td>${data.email_not || '—'}</td></tr>
  </table>
  <h2>4. Local monitorado</h2>
  <table>
    <tr><td class="k">Endereço</td><td>${data.local_igual ? 'O mesmo do item 3' : `${data.loc_end || ''}, ${data.loc_mun || ''}/${data.loc_uf || ''}, CEP ${data.loc_cep || ''}`}</td></tr>
    <tr><td class="k">Tipo de imóvel / Internet</td><td>${data.loc_tipo || '—'} · ${data.loc_net || '—'}</td></tr>
    <tr><td class="k">Responsável no local</td><td>${[data.loc_resp_nome, data.loc_resp_cel].filter(Boolean).join(' — ') || data.loc_resp || '—'} (${data.loc_hor || '—'})</td></tr>
  </table>
  <h2>5. Contatos para acionamento</h2>
  <table>
    <thead><tr><th>Ordem</th><th>Nome</th><th>Celular</th><th>Vínculo</th></tr></thead>
    <tbody>${contatosRows || '<tr><td colspan="4">Nenhum contato informado</td></tr>'}</tbody>
  </table>
  <div class="ass">
    <div class="linha"></div>
    <strong>${isPf ? data.pf_nome || '' : data.rep_nome || ''}</strong><br/>
    CPF ${isPf ? data.pf_cpf || '—' : data.rep_cpf || '—'} · ${isPf ? 'Contratante' : `${data.rep_cargo || 'Representante'} – ${data.pj_razao || ''}`}
  </div>
  <script>window.onload = () => window.print();</script>
</body>
</html>`);
    win.document.close();
  };

  return (
    <div className="space-y-5 max-h-[75vh] overflow-y-auto pr-1">
      {/* Top Header Summary */}
      <div className="p-4 rounded-xl bg-brand-primary/5 border border-brand-primary/20 flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-brand-primary text-white">
              {isPf ? 'Pessoa Física (PF)' : 'Pessoa Jurídica (PJ)'}
            </span>
            {data.proposta && (
              <span className="px-2.5 py-0.5 rounded-md text-xs font-mono font-bold bg-bg-surface border border-border-subtle text-text-primary">
                Proposta {data.proposta}
              </span>
            )}
            {data.vendedor && (
              <span className="text-xs text-text-muted">
                Consultor: <strong className="text-text-primary">{data.vendedor}</strong>
              </span>
            )}
          </div>
          <p className="text-xs text-text-muted">
            {submittedAt && <>Enviada pelo cliente em <strong>{new Date(submittedAt).toLocaleString('pt-BR')}</strong></>}
            {approvedAt && <> · Aprovada em <strong>{new Date(approvedAt).toLocaleString('pt-BR')}</strong></>}
          </p>
        </div>

        <Button type="button" variant="outline" onClick={handlePrintFicha} className="text-xs flex items-center gap-1.5">
          <Printer className="w-3.5 h-3.5" />
          Imprimir / Salvar PDF
        </Button>
      </div>

      {/* 1. Dados da Empresa ou Pessoa Física */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
        <h4 className="text-sm font-bold text-text-primary flex items-center gap-2 border-b border-border-subtle pb-2">
          {isPf ? <User className="w-4 h-4 text-brand-primary" /> : <Building2 className="w-4 h-4 text-brand-primary" />}
          {isPf ? '1. Dados do Contratante (Pessoa Física)' : '1. Dados da Empresa (Pessoa Jurídica)'}
        </h4>

        {isPf ? (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <FieldItem label="Nome Completo" value={data.pf_nome} span2 />
            <FieldItem label="Nome Social" value={data.pf_nome_social} />
            <FieldItem label="CPF" value={data.pf_cpf} />
            <FieldItem label="Tipo de Documento" value={data.pf_doc_tipo} />
            <FieldItem label="Nº RG / Órgão Emissor" value={data.pf_rg} />
            <FieldItem label="Data de Nascimento" value={formatDateBr(data.pf_nasc)} />
            <FieldItem label="Nacionalidade" value={data.pf_nac} />
            <FieldItem label="Estado Civil" value={data.pf_ec} />
            <FieldItem label="Profissão / Ocupação" value={data.pf_prof} />
            <FieldItem label="Celular / WhatsApp" value={data.pf_cel} />
            <FieldItem label="E-mail Pessoal" value={data.pf_email} />
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <FieldItem label="Razão Social" value={data.pj_razao} span2 />
            <FieldItem label="CNPJ" value={data.pj_cnpj} />
            <FieldItem label="Nome Fantasia" value={data.pj_fantasia} />
            <FieldItem label="Inscrição Estadual" value={data.pj_ie} />
            <FieldItem label="Inscrição Municipal" value={data.pj_im} />
            <FieldItem label="Data de Abertura" value={formatDateBr(data.pj_abertura)} />
            <FieldItem label="CNAE Principal" value={data.pj_cnae} span2 />
            <FieldItem label="Tipo de Entidade" value={data.pj_ent} span2 />
            <FieldItem label="Regime Tributário" value={data.pj_regime} />
          </div>
        )}
      </div>

      {/* 2. Representante Legal / Procurador */}
      {(!isPf || data.pf_tem_proc) && (
        <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
          <h4 className="text-sm font-bold text-text-primary flex items-center gap-2 border-b border-border-subtle pb-2">
            <User className="w-4 h-4 text-brand-primary" />
            {isPf ? '2. Procurador' : '2. Representante Legal (Signatário)'}
          </h4>

          {isPf ? (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <FieldItem label="Nome do Procurador" value={data.proc_nome} span2 />
              <FieldItem label="CPF" value={data.proc_cpf} />
              <FieldItem label="Documento" value={data.proc_doc} />
              <FieldItem label="E-mail (Clicksign)" value={data.proc_email} />
              <FieldItem label="Celular" value={data.proc_cel} />
              <FieldItem label="Instrumento / Procuração" value={data.proc_inst} span2 />
            </div>
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <FieldItem label="Nome Completo" value={data.rep_nome} span2 />
                <FieldItem label="CPF" value={data.rep_cpf} />
                <FieldItem label="Cargo / Qualificação" value={data.rep_cargo} />
                <FieldItem label="Origem dos Poderes" value={data.rep_poderes} />
                <FieldItem label="Celular / WhatsApp" value={data.rep_cel} />
                <FieldItem label="E-mail para Assinatura (Clicksign)" value={data.rep_email} span2 />
              </div>

              {data.tem_sig2 && (
                <div className="pt-3 border-t border-border-subtle">
                  <p className="text-xs font-bold text-brand-primary mb-2">2º Signatário</p>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <FieldItem label="Nome Completo" value={data.sig2_nome} span2 />
                    <FieldItem label="CPF" value={data.sig2_cpf} />
                    <FieldItem label="Cargo" value={data.sig2_cargo} />
                    <FieldItem label="E-mail (Clicksign)" value={data.sig2_email} />
                    <FieldItem label="Celular" value={data.sig2_cel} />
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* 3. Endereço & Contatos Financeiros */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
        <h4 className="text-sm font-bold text-text-primary flex items-center gap-2 border-b border-border-subtle pb-2">
          <MapPin className="w-4 h-4 text-brand-primary" />
          3. Endereço Principal &amp; Contatos de Cobrança
        </h4>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <FieldItem label="CEP" value={data.end_cep} />
          <FieldItem label="Logradouro" value={data.end_log} span2 />
          <FieldItem label="Número" value={data.end_num} />
          <FieldItem label="Complemento" value={data.end_comp} />
          <FieldItem label="Bairro" value={data.end_bairro} />
          <FieldItem label="Município / UF" value={`${data.end_mun || '—'} / ${data.end_uf || '—'}`} />
          {!isPf && <FieldItem label="Telefone Comercial" value={data.pj_tel} />}
          {!isPf && (
            <FieldItem
              label="Responsável Financeiro"
              value={[data.pj_fin_nome, data.pj_fin_tel].filter(Boolean).join(' — ') || data.pj_fin}
            />
          )}
          <FieldItem label="E-mail NF e Boletos" value={data.email_fin} />
          <FieldItem label="E-mail Notificações / Contrato" value={data.email_not} />
        </div>
      </div>

      {/* 4. Local Monitorado */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
        <h4 className="text-sm font-bold text-text-primary flex items-center gap-2 border-b border-border-subtle pb-2">
          <ShieldCheck className="w-4 h-4 text-brand-primary" />
          4. Local Monitorado / Instalação
        </h4>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <FieldItem
            label="Endereço do Local"
            value={
              data.local_igual
                ? 'Mesmo endereço principal (Item 3)'
                : `${data.loc_end || ''} — ${data.loc_mun || ''}/${data.loc_uf || ''} (CEP ${data.loc_cep || '—'})`
            }
            span2
          />
          <FieldItem label="Tipo de Imóvel" value={data.loc_tipo} />
          <FieldItem label="Internet Disponível" value={data.loc_net} />
          <FieldItem label="Ponto de Referência" value={data.loc_ref} />
          <FieldItem
            label="Responsável no Local"
            value={[data.loc_resp_nome, data.loc_resp_cel].filter(Boolean).join(' — ') || data.loc_resp}
          />
          <FieldItem label="Horário de Funcionamento" value={data.loc_hor} />
        </div>
      </div>

      {/* 5. Contatos para Acionamento */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
        <h4 className="text-sm font-bold text-text-primary flex items-center gap-2 border-b border-border-subtle pb-2">
          <PhoneCall className="w-4 h-4 text-brand-primary" />
          5. Contatos para Acionamento da Central ({contatos.length})
        </h4>
        {contatos.length === 0 ? (
          <p className="text-xs text-text-muted italic">Nenhum contato informado.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="bg-bg-deep text-text-muted uppercase text-[11px]">
                  <th className="py-2 px-3 text-left w-14">Ordem</th>
                  <th className="py-2 px-3 text-left">Nome</th>
                  <th className="py-2 px-3 text-left">Celular / WhatsApp</th>
                  <th className="py-2 px-3 text-left">Vínculo</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {contatos.map((c: any, idx: number) => (
                  <tr key={idx}>
                    <td className="py-2 px-3 font-bold text-text-muted">{idx + 1}º</td>
                    <td className="py-2 px-3 font-semibold text-text-primary">{c.nome || '—'}</td>
                    <td className="py-2 px-3 font-mono text-text-primary">{c.celular || '—'}</td>
                    <td className="py-2 px-3 text-text-secondary">{c.vinculo || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* 6. Unidades adicionais (se houver) */}
      {unidades.length > 0 && (
        <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
          <h4 className="text-sm font-bold text-text-primary border-b border-border-subtle pb-2">
            Outras Unidades Incluídas ({unidades.length})
          </h4>
          <div className="space-y-2">
            {unidades.map((u: any, idx: number) => (
              <div key={idx} className="p-2.5 rounded-lg bg-bg-deep text-xs flex flex-wrap gap-3">
                <span className="font-bold text-text-muted">#{idx + 1}</span>
                <span className="font-mono font-semibold text-text-primary">{u.cnpj || '—'}</span>
                <span className="text-text-secondary">{u.endereco || '—'}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 7. Documentos anexados */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
        <div className="flex items-center justify-between border-b border-border-subtle pb-2">
          <h4 className="text-sm font-bold text-text-primary flex items-center gap-2">
            <FileText className="w-4 h-4 text-brand-primary" />
            Documentos Anexados ({attachments.length})
          </h4>
          <span className="inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-300">
            <Lock className="w-3 h-3" /> Acesso Autenticado
          </span>
        </div>
        {attachments.length === 0 ? (
          <p className="text-xs text-text-muted italic">Nenhum arquivo anexado.</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {attachments.map(att => (
              <button
                key={att.id}
                type="button"
                onClick={() => handleOpenSecureAttachment(att)}
                disabled={openingAttId === att.id}
                className="text-left p-2.5 rounded-lg border border-border-subtle bg-bg-deep/50 hover:border-brand-primary/50 flex items-center gap-2.5 text-xs transition-colors cursor-pointer disabled:opacity-60"
              >
                {openingAttId === att.id ? (
                  <Loader2 className="w-4 h-4 text-brand-primary animate-spin shrink-0" />
                ) : (
                  <FileText className="w-4 h-4 text-brand-primary shrink-0" />
                )}
                <div className="min-w-0 flex-1">
                  <p className="font-semibold text-text-primary truncate">{att.doc_label}</p>
                  <p className="text-text-muted truncate">{att.file_name}</p>
                </div>
                <ExternalLink className="w-3.5 h-3.5 text-text-muted shrink-0" />
              </button>
            ))}
          </div>
        )}
      </div>

      {/* 8 & 9. Ciência e Declarações LGPD */}
      <div className="rounded-xl border border-border-subtle bg-bg-surface p-4 space-y-3">
        <h4 className="text-sm font-bold text-text-primary flex items-center gap-2 border-b border-border-subtle pb-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600" />
          Ciência das Condições &amp; Declarações LGPD
        </h4>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <BoolBadge ok={Boolean(data?.ciencia?.a)} label="(a) Mensalidade por mês vencido e pró-rata de ativação" />
          <BoolBadge ok={Boolean(data?.ciencia?.b)} label="(b) Suspensão automática após 10 dias de atraso" />
          <BoolBadge ok={Boolean(data?.ciencia?.c)} label="(c) Devolução dos equipamentos da STELSEG ao final" />
          <BoolBadge ok={Boolean(data?.declaracoes?.ver)} label="Declaração de veracidade das informações" />
          <BoolBadge ok={Boolean(data?.declaracoes?.cont)} label="Autorização dos contatos de acionamento (Central)" />
          <BoolBadge ok={Boolean(data?.declaracoes?.cred)} label="Autorização para análise cadastral e de crédito" />
          <BoolBadge ok={Boolean(data?.declaracoes?.lgpd)} label="Ciência do tratamento de dados pessoais (LGPD)" />
        </div>
      </div>
    </div>
  );
};

export default FichaCadastralDataViewer;
