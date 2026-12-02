import React from 'react';
import {
  TrendingUp,
  RefreshCw,
  Download,
  Loader2,
  Activity,
  DollarSign,
  Wallet,
  Calendar,
  Building2,
} from 'lucide-react';
import { Button } from '../../../components/ui/Button';

interface TaxLine {
  percent: number;
  valor: number;
}

export interface ExpressDreData {
  header: {
    cliente_nome: string;
    cidade: string;
    estado: string;
    vendedor_nome: string;
    responsavel_nome: string;
    numero_oportunidade: string;
    data_fechamento?: string | null;
    is_rental: boolean;
    is_express?: boolean;
    has_venda: boolean;
    has_locacao: boolean;
    prazo_contrato_meses?: number | null;
    mensalidade_recorrente?: number;
    valor_venda_unica?: number;
    venda_markup_produtos: number;
    investimento_total: number;
    custo_total_projeto: number;
    receita_contratada: number;
    lucro_liquido: number;
    margem_liquida: number;
    payback_meses: number;
    payback_meses_str: string;
  };
  entradas: {
    total_produtos: number;
    total_servicos: number;
    restituicao_icms_st: number;
    juros_parcelamento: number;
    total_entradas: number;
  };
  saidas: {
    fornecedores: { nome: string; valor: number }[];
    impostos_compra: {
      ipi: TaxLine;
      icms_st: TaxLine;
      difal: TaxLine;
    };
    impostos_venda: {
      pis: TaxLine;
      cofins: TaxLine;
      icms: TaxLine;
      ipi: TaxLine;
      iss: TaxLine;
      irpj: TaxLine;
      csll: TaxLine;
    };
    impostos_instalacao: {
      pis: TaxLine;
      cofins: TaxLine;
      icms: TaxLine;
      iss: TaxLine;
      irpj: TaxLine;
      csll: TaxLine;
      total: number;
    };
    impostos_locacao: {
      pis: TaxLine;
      cofins: TaxLine;
      irpj: TaxLine;
      csll: TaxLine;
      iss?: TaxLine;
      total: number;
    };
    despesas_venda: {
      frete?: TaxLine;
      comissao: TaxLine;
      comissao_dsr?: TaxLine;
      comissao_fgts?: TaxLine;
      comissao_inss?: TaxLine;
      comissao_demais?: TaxLine;
      despesa_operacional?: TaxLine;
      despesas_administrativas: TaxLine;
    };
    custos_operacionais?: {
      monitoramento: TaxLine;
      manutencao: TaxLine & { detalhes?: { tipo: string; percent: number; valor: number }[] };
      total: number;
    };
    total_saidas: number;
  };
  lucro_ebitda: number;
  margem_liquida: number;
}

interface ExpressDrvPanelProps {
  dreData: ExpressDreData | null;
  loadingDre: boolean;
  downloadingPdf: boolean;
  hasUnsavedChanges?: boolean;
  onRefresh: () => void;
  onDownloadPdf: () => void;
}

const fmtCurrency = (val: number | string | undefined | null) =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(val || 0));

const fmtPct = (val: number | string | undefined | null) =>
  `${Number(val || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })} %`;

export const ExpressDrvPanel: React.FC<ExpressDrvPanelProps> = ({
  dreData,
  loadingDre,
  downloadingPdf,
  hasUnsavedChanges = false,
  onRefresh,
  onDownloadPdf,
}) => {
  return (
    <div className="bg-bg-card border border-border-subtle rounded-2xl p-6 shadow-sm space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-border-subtle pb-4">
        <div>
          <h2 className="text-lg font-bold text-text-primary flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-emerald-600" />
            Demonstrativo de Resultado de Venda (DRV)
          </h2>
          <p className="text-xs text-text-muted mt-1">
            Memória de cálculo consolidada da Venda Express com receitas, tributos, custos de estoque/fornecedores, comissões e resultado operacional.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={onRefresh}
            disabled={loadingDre}
            className="flex items-center gap-1.5 text-xs font-semibold"
          >
            <RefreshCw className={`w-4 h-4 ${loadingDre ? 'animate-spin' : ''}`} />
            Atualizar DRV
          </Button>
          {dreData && (
            <Button
              type="button"
              onClick={onDownloadPdf}
              disabled={downloadingPdf}
              className="bg-brand-primary hover:bg-brand-primary/90 text-white flex items-center gap-1.5 text-xs font-semibold"
            >
              {downloadingPdf ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              Exportar PDF
            </Button>
          )}
        </div>
      </div>

      {hasUnsavedChanges && (
        <div className="px-4 py-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 text-xs text-amber-800 dark:text-amber-300 font-medium">
          Atenção: o DRV reflete os dados salvos da Venda Express. Caso tenha alterado kits ou descontos agora, clique em <strong>Salvar alterações de venda</strong> para atualizar o demonstrativo.
        </div>
      )}

      {loadingDre ? (
        <div className="flex flex-col items-center justify-center py-20 gap-3">
          <Loader2 className="w-8 h-8 text-brand-primary animate-spin" />
          <p className="text-sm text-text-muted font-medium">
            Consolidando memória financeiro-tributária da Venda Express...
          </p>
        </div>
      ) : !dreData ? (
        <div className="text-center py-16 text-text-muted bg-bg-surface border border-border-subtle rounded-xl text-sm">
          Nenhum dado de DRV carregado. Clique em <strong>Atualizar DRV</strong> para calcular.
        </div>
      ) : (
        <div className="space-y-6">
          {/* KPI Summary Strip */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-bg-surface border border-border-subtle rounded-xl p-4 flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-text-muted block">
                  Receita Contratada Total
                </span>
                <p className="text-xl font-extrabold font-mono text-emerald-600 dark:text-emerald-400 mt-1">
                  {fmtCurrency(dreData.entradas.total_entradas)}
                </p>
                {dreData.header.has_locacao && (dreData.header.mensalidade_recorrente || 0) > 0 && (
                  <span className="text-[11px] text-text-muted block mt-0.5 font-mono">
                    Mensalidade: {fmtCurrency(dreData.header.mensalidade_recorrente)}/mês ({dreData.header.prazo_contrato_meses || 36}x)
                  </span>
                )}
              </div>
              <div className="w-10 h-10 rounded-xl bg-emerald-500/10 text-emerald-600 flex items-center justify-center shrink-0">
                <DollarSign className="w-5 h-5" />
              </div>
            </div>

            <div className="bg-bg-surface border border-border-subtle rounded-xl p-4 flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-text-muted block">
                  Investimento / Aquisição
                </span>
                <p className="text-xl font-extrabold font-mono text-text-primary mt-1">
                  {fmtCurrency(dreData.header.investimento_total)}
                </p>
                <span className="text-[11px] text-text-muted block mt-0.5 font-mono">
                  {dreData.header.has_venda
                    ? `Fator/MKP Venda: ${Number(dreData.header.venda_markup_produtos || 1).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
                    : `Payback: ${dreData.header.payback_meses_str || 'N/A'}`}
                </span>
              </div>
              <div className="w-10 h-10 rounded-xl bg-sky-500/10 text-sky-600 flex items-center justify-center shrink-0">
                <Wallet className="w-5 h-5" />
              </div>
            </div>

            <div className="bg-bg-surface border border-border-subtle rounded-xl p-4 flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-text-muted block">
                  Lucro Operacional (EBITDA)
                </span>
                <p
                  className={`text-xl font-extrabold font-mono mt-1 ${
                    Number(dreData.lucro_ebitda) >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600'
                  }`}
                >
                  {fmtCurrency(dreData.lucro_ebitda)}
                </p>
                <span className="text-[11px] text-text-muted block mt-0.5 font-mono">
                  Saídas Totais: {fmtCurrency(dreData.saidas.total_saidas)}
                </span>
              </div>
              <div
                className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                  Number(dreData.lucro_ebitda) >= 0 ? 'bg-emerald-500/10 text-emerald-600' : 'bg-rose-500/10 text-rose-600'
                }`}
              >
                <TrendingUp className="w-5 h-5" />
              </div>
            </div>

            <div className="bg-bg-surface border border-border-subtle rounded-xl p-4 flex items-center justify-between">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-wider text-text-muted block">
                  Margem Líquida
                </span>
                <p
                  className={`text-xl font-extrabold font-mono mt-1 ${
                    Number(dreData.margem_liquida) >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-600'
                  }`}
                >
                  {fmtPct(dreData.margem_liquida)}
                </p>
                {dreData.header.has_locacao && (
                  <span className="text-[11px] text-text-muted block mt-0.5 font-mono">
                    Payback Capex: {dreData.header.payback_meses_str || '0.0 meses'}
                  </span>
                )}
              </div>
              <div
                className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                  Number(dreData.margem_liquida) >= 0 ? 'bg-emerald-500/10 text-emerald-600' : 'bg-rose-500/10 text-rose-600'
                }`}
              >
                <Activity className="w-5 h-5" />
              </div>
            </div>
          </div>

          {/* Header Metadata Bar */}
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4 bg-bg-surface border border-border-subtle p-4 rounded-xl text-xs">
            <div>
              <span className="text-[10px] uppercase font-bold tracking-wider text-text-muted flex items-center gap-1">
                <Building2 className="w-3 h-3" /> Cliente
              </span>
              <span className="text-sm font-semibold text-text-primary block mt-0.5 truncate">
                {dreData.header.cliente_nome}
              </span>
              <span className="text-text-muted block mt-0.5">
                {dreData.header.cidade}
                {dreData.header.estado ? ` - ${dreData.header.estado}` : ''}
              </span>
            </div>

            <div>
              <span className="text-[10px] uppercase font-bold tracking-wider text-text-muted block">
                Representante / Vendedor
              </span>
              <span className="text-sm font-semibold text-text-primary block mt-0.5">
                {dreData.header.vendedor_nome}
              </span>
            </div>

            <div>
              <span className="text-[10px] uppercase font-bold tracking-wider text-text-muted block">
                Proposta Comercial
              </span>
              <span className="text-sm font-semibold font-mono text-text-primary block mt-0.5">
                {dreData.header.numero_oportunidade}
              </span>
              <span className="text-text-muted block mt-0.5">
                Data base:{' '}
                {dreData.header.data_fechamento
                  ? new Date(dreData.header.data_fechamento).toLocaleDateString('pt-BR')
                  : 'Em aberto'}
              </span>
            </div>

            <div>
              <span className="text-[10px] uppercase font-bold tracking-wider text-text-muted block">
                Composição da Venda
              </span>
              <span className="text-sm font-semibold text-text-primary block mt-0.5">
                {dreData.header.has_venda && dreData.header.has_locacao
                  ? 'Híbrida (Venda + Recorrência)'
                  : dreData.header.has_locacao
                  ? 'Recorrência Mensal'
                  : 'Venda Única'}
              </span>
              {(dreData.header.valor_venda_unica || 0) > 0 && dreData.header.has_locacao && (
                <span className="text-text-muted font-mono block mt-0.5">
                  Venda Única: {fmtCurrency(dreData.header.valor_venda_unica)}
                </span>
              )}
            </div>

            <div>
              <span className="text-[10px] uppercase font-bold tracking-wider text-text-muted flex items-center gap-1">
                <Calendar className="w-3 h-3" /> Horizonte do DRV
              </span>
              <span className="text-sm font-semibold text-text-primary block mt-0.5">
                {dreData.header.has_locacao
                  ? `${dreData.header.prazo_contrato_meses || 36} meses (Contrato)`
                  : 'Faturamento Único'}
              </span>
            </div>
          </div>

          {/* Structured DRV Table */}
          <div className="border border-border-subtle rounded-xl overflow-x-auto bg-bg-surface">
            <table className="w-full text-sm text-left border-collapse min-w-[640px]">
              <thead>
                <tr className="bg-bg-deep/30 border-b border-border-subtle">
                  <th className="py-3 px-4 font-bold text-xs uppercase text-text-muted tracking-wider">
                    Descrição da Conta (DRV)
                  </th>
                  <th className="py-3 px-4 text-right font-bold text-xs uppercase text-text-muted tracking-wider w-32">
                    %
                  </th>
                  <th className="py-3 px-4 text-right font-bold text-xs uppercase text-text-muted tracking-wider w-48">
                    Valor (R$)
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle/50">
                {/* ENTRADAS */}
                <tr className="bg-emerald-500/10 font-bold text-emerald-800 dark:text-emerald-300">
                  <td className="py-3 px-4">ENTRADAS (RECEITA BRUTA)</td>
                  <td className="py-3 px-4 text-right font-mono">100,00 %</td>
                  <td className="py-3 px-4 text-right font-mono">(+) {fmtCurrency(dreData.entradas.total_entradas)}</td>
                </tr>

                <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                  <td className="py-2.5 px-6 flex items-center gap-2">
                    <span className="text-xs text-emerald-600 font-bold">(+)</span>
                    {dreData.header.has_venda && dreData.header.has_locacao
                      ? `Recorrência Mensal (${dreData.header.prazo_contrato_meses || 36}x mensalidades)`
                      : dreData.header.is_rental
                      ? `Valores de Mensalidades (${dreData.header.prazo_contrato_meses || 36} meses)`
                      : 'Valor Total Produtos'}
                  </td>
                  <td className="py-2.5 px-4 text-right text-text-muted font-mono">
                    {dreData.entradas.total_entradas > 0
                      ? fmtPct((Number(dreData.entradas.total_produtos) / Number(dreData.entradas.total_entradas)) * 100)
                      : '-'}
                  </td>
                  <td className="py-2.5 px-4 text-right text-text-primary font-mono">
                    {fmtCurrency(dreData.entradas.total_produtos)}
                  </td>
                </tr>

                <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                  <td className="py-2.5 px-6 flex items-center gap-2">
                    <span className="text-xs text-emerald-600 font-bold">(+)</span>
                    {dreData.header.has_venda && dreData.header.has_locacao
                      ? 'Venda Única (Equipamentos / Instalação)'
                      : dreData.header.is_rental
                      ? 'Instalação de Equipamentos / Serviços Únicos'
                      : 'Valor Total Serviços'}
                  </td>
                  <td className="py-2.5 px-4 text-right text-text-muted font-mono">
                    {dreData.entradas.total_entradas > 0
                      ? fmtPct((Number(dreData.entradas.total_servicos) / Number(dreData.entradas.total_entradas)) * 100)
                      : '-'}
                  </td>
                  <td className="py-2.5 px-4 text-right text-text-primary font-mono">
                    {fmtCurrency(dreData.entradas.total_servicos)}
                  </td>
                </tr>

                {Number(dreData.entradas.juros_parcelamento) > 0 && (
                  <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors bg-sky-500/5">
                    <td className="py-2.5 px-6 flex items-center gap-2 font-medium text-sky-700 dark:text-sky-300">
                      <span className="text-xs text-sky-600 font-bold">(+)</span>
                      Juros de Parcelamento (Receita Financeira)
                    </td>
                    <td className="py-2.5 px-4 text-right text-text-muted font-mono">
                      {dreData.entradas.total_entradas > 0
                        ? fmtPct((Number(dreData.entradas.juros_parcelamento) / Number(dreData.entradas.total_entradas)) * 100)
                        : '-'}
                    </td>
                    <td className="py-2.5 px-4 text-right text-sky-700 dark:text-sky-300 font-mono font-semibold">
                      {fmtCurrency(dreData.entradas.juros_parcelamento)}
                    </td>
                  </tr>
                )}

                {Number(dreData.entradas.restituicao_icms_st) > 0 && (
                  <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors bg-emerald-500/5">
                    <td className="py-2.5 px-6 flex items-center gap-2 font-medium text-emerald-700 dark:text-emerald-400">
                      <span className="text-xs text-emerald-600 font-bold">(+)</span>
                      Restituição ICMS ST
                    </td>
                    <td className="py-2.5 px-4 text-right text-text-muted font-mono">-</td>
                    <td className="py-2.5 px-4 text-right text-emerald-700 dark:text-emerald-400 font-mono">
                      {fmtCurrency(dreData.entradas.restituicao_icms_st)}
                    </td>
                  </tr>
                )}

                {/* SAÍDAS */}
                <tr className="bg-rose-500/10 font-bold text-rose-800 dark:text-rose-300">
                  <td className="py-3 px-4">SAÍDAS (CUSTOS, IMPOSTOS E DESPESAS)</td>
                  <td className="py-3 px-4 text-right font-mono">
                    {dreData.entradas.total_entradas > 0
                      ? fmtPct((Number(dreData.saidas.total_saidas) / Number(dreData.entradas.total_entradas)) * 100)
                      : '-'}
                  </td>
                  <td className="py-3 px-4 text-right font-mono">(-) {fmtCurrency(dreData.saidas.total_saidas)}</td>
                </tr>

                {/* Fornecedores / Estoque */}
                <tr className="text-text-muted bg-bg-deep/15 text-xs font-bold uppercase tracking-wider">
                  <td className="py-1.5 px-6" colSpan={3}>
                    Pagamento a Fornecedores / Custo de Estoque
                  </td>
                </tr>
                {dreData.saidas.fornecedores.length === 0 ? (
                  <tr className="text-text-muted">
                    <td className="py-2 px-8 text-xs italic" colSpan={2}>
                      Sem aquisição de equipamentos/produtos físicos
                    </td>
                    <td className="py-2 px-4 text-right font-mono">{fmtCurrency(0)}</td>
                  </tr>
                ) : (
                  dreData.saidas.fornecedores.map((f, idx) => (
                    <tr key={idx} className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                      <td className="py-2.5 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(-)</span>
                        Origem / Fornecedor: <strong>{f.nome}</strong>
                      </td>
                      <td className="py-2.5 px-4 text-right text-text-muted font-mono">
                        {dreData.entradas.total_entradas > 0
                          ? fmtPct((Number(f.valor) / Number(dreData.entradas.total_entradas)) * 100)
                          : '-'}
                      </td>
                      <td className="py-2.5 px-4 text-right text-text-primary font-mono">{fmtCurrency(f.valor)}</td>
                    </tr>
                  ))
                )}
                {(() => {
                  const totalFornecedores = dreData.saidas.fornecedores.reduce((s, f) => s + Number(f.valor || 0), 0);
                  return (
                    <tr className="font-semibold text-text-secondary bg-rose-500/5">
                      <td className="py-2 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(=)</span>
                        Total Pagamento a Fornecedores / Estoque
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">-</td>
                      <td className="py-2 px-4 text-right text-rose-700 dark:text-rose-400 font-mono">
                        {fmtCurrency(totalFornecedores)}
                      </td>
                    </tr>
                  );
                })()}

                {/* Impostos de Compra */}
                <tr className="text-text-muted bg-bg-deep/15 text-xs font-bold uppercase tracking-wider">
                  <td className="py-1.5 px-6" colSpan={3}>
                    Impostos de Compra (FPC)
                  </td>
                </tr>
                {[
                  { label: 'IPI Compra', data: dreData.saidas.impostos_compra.ipi },
                  { label: 'ICMS ST Compra', data: dreData.saidas.impostos_compra.icms_st },
                  { label: 'DIFAL Compra', data: dreData.saidas.impostos_compra.difal },
                ].map((row) => (
                  <tr key={row.label} className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                    <td className="py-2 px-8 flex items-center gap-2">
                      <span className="text-xs text-rose-600 font-bold">(-)</span>
                      {row.label}
                    </td>
                    <td className="py-2 px-4 text-right text-text-muted font-mono">{fmtPct(row.data?.percent)}</td>
                    <td className="py-2 px-4 text-right text-text-primary font-mono">{fmtCurrency(row.data?.valor)}</td>
                  </tr>
                ))}
                {(() => {
                  const totalImpCompra =
                    Number(dreData.saidas.impostos_compra.ipi?.valor || 0) +
                    Number(dreData.saidas.impostos_compra.icms_st?.valor || 0) +
                    Number(dreData.saidas.impostos_compra.difal?.valor || 0);
                  return (
                    <tr className="font-semibold text-text-secondary bg-rose-500/5">
                      <td className="py-2 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(=)</span>
                        Total Impostos de Compra
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">-</td>
                      <td className="py-2 px-4 text-right text-rose-700 dark:text-rose-400 font-mono">
                        {fmtCurrency(totalImpCompra)}
                      </td>
                    </tr>
                  );
                })()}

                {/* Impostos de Venda / Recorrência */}
                <tr className="text-text-muted bg-bg-deep/15 text-xs font-bold uppercase tracking-wider">
                  <td className="py-1.5 px-6" colSpan={3}>
                    Impostos de Faturamento (FPV)
                  </td>
                </tr>

                {dreData.header.is_rental ? (
                  <>
                    {(dreData.header.has_venda || Number(dreData.saidas.impostos_instalacao?.total || 0) > 0) && (
                      <>
                        <tr className="text-text-muted bg-bg-deep/5 text-xs font-bold uppercase tracking-wider">
                          <td className="py-1.5 px-8" colSpan={3}>
                            {dreData.header.has_venda
                              ? `Impostos de Venda Única / Instalação (${fmtCurrency(dreData.saidas.impostos_instalacao.total)})`
                              : `Impostos de Instalação (${fmtCurrency(dreData.saidas.impostos_instalacao.total)})`}
                          </td>
                        </tr>
                        {[
                          { label: 'PIS', data: dreData.saidas.impostos_instalacao.pis },
                          { label: 'COFINS', data: dreData.saidas.impostos_instalacao.cofins },
                          { label: 'ICMS', data: dreData.saidas.impostos_instalacao.icms },
                          { label: 'ISS', data: dreData.saidas.impostos_instalacao.iss },
                          { label: 'IRPJ', data: dreData.saidas.impostos_instalacao.irpj },
                          { label: 'CSLL', data: dreData.saidas.impostos_instalacao.csll },
                        ].map((row) => (
                          <tr key={`inst-${row.label}`} className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                            <td className="py-2 px-10 flex items-center gap-2">
                              <span className="text-xs text-rose-600 font-bold">(-)</span>
                              {row.label}
                            </td>
                            <td className="py-2 px-4 text-right text-text-muted font-mono">{fmtPct(row.data?.percent)}</td>
                            <td className="py-2 px-4 text-right text-text-primary font-mono">{fmtCurrency(row.data?.valor)}</td>
                          </tr>
                        ))}
                        <tr className="font-semibold text-text-secondary bg-rose-500/5">
                          <td className="py-2 px-10 flex items-center gap-2">
                            <span className="text-xs text-rose-600 font-bold">(=)</span>
                            {dreData.header.has_venda ? 'Total Impostos de Venda Única' : 'Total Impostos de Instalação'}
                          </td>
                          <td className="py-2 px-4 text-right text-text-muted font-mono">-</td>
                          <td className="py-2 px-4 text-right text-rose-700 dark:text-rose-400 font-mono">
                            {fmtCurrency(dreData.saidas.impostos_instalacao.total)}
                          </td>
                        </tr>
                      </>
                    )}

                    <tr className="text-text-muted bg-bg-deep/5 text-xs font-bold uppercase tracking-wider">
                      <td className="py-1.5 px-8" colSpan={3}>
                        Impostos de Recorrência Mensal — Locação / Comodato ({fmtCurrency(dreData.saidas.impostos_locacao.total)})
                      </td>
                    </tr>
                    {[
                      { label: 'PIS', data: dreData.saidas.impostos_locacao.pis },
                      { label: 'COFINS', data: dreData.saidas.impostos_locacao.cofins },
                      { label: 'IRPJ', data: dreData.saidas.impostos_locacao.irpj },
                      { label: 'CSLL', data: dreData.saidas.impostos_locacao.csll },
                      ...(dreData.saidas.impostos_locacao.iss ? [{ label: 'ISS', data: dreData.saidas.impostos_locacao.iss }] : []),
                    ].map((row) => (
                      <tr key={`loc-${row.label}`} className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                        <td className="py-2 px-10 flex items-center gap-2">
                          <span className="text-xs text-rose-600 font-bold">(-)</span>
                          {row.label}
                        </td>
                        <td className="py-2 px-4 text-right text-text-muted font-mono">{fmtPct(row.data?.percent)}</td>
                        <td className="py-2 px-4 text-right text-text-primary font-mono">{fmtCurrency(row.data?.valor)}</td>
                      </tr>
                    ))}
                    <tr className="font-semibold text-text-secondary bg-rose-500/5">
                      <td className="py-2 px-10 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(=)</span>
                        Total Impostos de Recorrência Mensal
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">-</td>
                      <td className="py-2 px-4 text-right text-rose-700 dark:text-rose-400 font-mono">
                        {fmtCurrency(dreData.saidas.impostos_locacao.total)}
                      </td>
                    </tr>
                  </>
                ) : (
                  <>
                    {[
                      { label: 'PIS', data: dreData.saidas.impostos_venda.pis },
                      { label: 'COFINS', data: dreData.saidas.impostos_venda.cofins },
                      { label: 'ICMS', data: dreData.saidas.impostos_venda.icms },
                      { label: 'IPI', data: dreData.saidas.impostos_venda.ipi },
                      { label: 'ISS', data: dreData.saidas.impostos_venda.iss },
                      { label: 'IRPJ', data: dreData.saidas.impostos_venda.irpj },
                      { label: 'CSLL', data: dreData.saidas.impostos_venda.csll },
                    ].map((row) => (
                      <tr key={`venda-${row.label}`} className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                        <td className="py-2 px-8 flex items-center gap-2">
                          <span className="text-xs text-rose-600 font-bold">(-)</span>
                          {row.label}
                        </td>
                        <td className="py-2 px-4 text-right text-text-muted font-mono">{fmtPct(row.data?.percent)}</td>
                        <td className="py-2 px-4 text-right text-text-primary font-mono">{fmtCurrency(row.data?.valor)}</td>
                      </tr>
                    ))}
                    {(() => {
                      const totalImpVenda =
                        Number(dreData.saidas.impostos_venda.pis?.valor || 0) +
                        Number(dreData.saidas.impostos_venda.cofins?.valor || 0) +
                        Number(dreData.saidas.impostos_venda.icms?.valor || 0) +
                        Number(dreData.saidas.impostos_venda.ipi?.valor || 0) +
                        Number(dreData.saidas.impostos_venda.iss?.valor || 0) +
                        Number(dreData.saidas.impostos_venda.irpj?.valor || 0) +
                        Number(dreData.saidas.impostos_venda.csll?.valor || 0) +
                        Number(dreData.saidas.impostos_instalacao?.total || 0);
                      return (
                        <tr className="font-semibold text-text-secondary bg-rose-500/5">
                          <td className="py-2 px-8 flex items-center gap-2">
                            <span className="text-xs text-rose-600 font-bold">(=)</span>
                            Total Impostos de Venda
                          </td>
                          <td className="py-2 px-4 text-right text-text-muted font-mono">-</td>
                          <td className="py-2 px-4 text-right text-rose-700 dark:text-rose-400 font-mono">
                            {fmtCurrency(totalImpVenda)}
                          </td>
                        </tr>
                      );
                    })()}
                  </>
                )}

                {/* Despesas de Venda */}
                <tr className="text-text-muted bg-bg-deep/15 text-xs font-bold uppercase tracking-wider">
                  <td className="py-1.5 px-6" colSpan={3}>
                    Despesas Comerciais &amp; Comissão (Política Comercial)
                  </td>
                </tr>
                {dreData.saidas.despesas_venda.frete && Number(dreData.saidas.despesas_venda.frete.valor) > 0 && (
                  <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                    <td className="py-2 px-8 flex items-center gap-2">
                      <span className="text-xs text-rose-600 font-bold">(-)</span>
                      Frete de Venda
                    </td>
                    <td className="py-2 px-4 text-right text-text-muted font-mono">
                      {fmtPct(dreData.saidas.despesas_venda.frete.percent)}
                    </td>
                    <td className="py-2 px-4 text-right text-text-primary font-mono">
                      {fmtCurrency(dreData.saidas.despesas_venda.frete.valor)}
                    </td>
                  </tr>
                )}

                {(() => {
                  const comVal = Number(dreData.saidas.despesas_venda.comissao?.valor || 0);
                  const dsrVal = Number(dreData.saidas.despesas_venda.comissao_dsr?.valor || 0);
                  const fgtsVal = Number(dreData.saidas.despesas_venda.comissao_fgts?.valor || 0);
                  const inssVal = Number(dreData.saidas.despesas_venda.comissao_inss?.valor || 0);
                  const demaisVal = Number(dreData.saidas.despesas_venda.comissao_demais?.valor || 0);
                  const comissaoTotalVal = comVal + dsrVal + fgtsVal + inssVal + demaisVal;
                  const comissaoTotalPct =
                    Number(dreData.entradas.total_entradas) > 0
                      ? (comissaoTotalVal / Number(dreData.entradas.total_entradas)) * 100
                      : 0;
                  return (
                    <>
                      <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors font-semibold">
                        <td className="py-2 px-8 flex items-center gap-2">
                          <span className="text-xs text-rose-600 font-bold">(-)</span>
                          Comissão Total (Bruta c/ Encargos)
                        </td>
                        <td className="py-2 px-4 text-right text-text-muted font-mono">{fmtPct(comissaoTotalPct)}</td>
                        <td className="py-2 px-4 text-right text-text-primary font-mono">
                          {fmtCurrency(comissaoTotalVal)}
                        </td>
                      </tr>
                      <tr className="text-text-muted text-xs hover:bg-bg-deep/5 transition-colors">
                        <td className="py-1.5 px-12 flex items-center gap-2">
                          <span className="text-rose-600/70 font-bold">(-)</span>
                          Comissão Líquida do Vendedor
                        </td>
                        <td className="py-1.5 px-4 text-right font-mono">
                          {fmtPct(dreData.saidas.despesas_venda.comissao?.percent)}
                        </td>
                        <td className="py-1.5 px-4 text-right font-mono">{fmtCurrency(comVal)}</td>
                      </tr>
                      {dsrVal > 0 && (
                        <tr className="text-text-muted text-xs hover:bg-bg-deep/5 transition-colors">
                          <td className="py-1.5 px-12 flex items-center gap-2">
                            <span className="text-rose-600/70 font-bold">(-)</span>
                            DSR sobre Comissão
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">
                            {fmtPct(dreData.saidas.despesas_venda.comissao_dsr?.percent)}
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">{fmtCurrency(dsrVal)}</td>
                        </tr>
                      )}
                      {fgtsVal > 0 && (
                        <tr className="text-text-muted text-xs hover:bg-bg-deep/5 transition-colors">
                          <td className="py-1.5 px-12 flex items-center gap-2">
                            <span className="text-rose-600/70 font-bold">(-)</span>
                            FGTS sobre Comissão
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">
                            {fmtPct(dreData.saidas.despesas_venda.comissao_fgts?.percent)}
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">{fmtCurrency(fgtsVal)}</td>
                        </tr>
                      )}
                      {inssVal > 0 && (
                        <tr className="text-text-muted text-xs hover:bg-bg-deep/5 transition-colors">
                          <td className="py-1.5 px-12 flex items-center gap-2">
                            <span className="text-rose-600/70 font-bold">(-)</span>
                            INSS sobre Comissão
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">
                            {fmtPct(dreData.saidas.despesas_venda.comissao_inss?.percent)}
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">{fmtCurrency(inssVal)}</td>
                        </tr>
                      )}
                      {demaisVal > 0 && (
                        <tr className="text-text-muted text-xs hover:bg-bg-deep/5 transition-colors">
                          <td className="py-1.5 px-12 flex items-center gap-2">
                            <span className="text-rose-600/70 font-bold">(-)</span>
                            Outros Encargos sobre Comissão
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">
                            {fmtPct(dreData.saidas.despesas_venda.comissao_demais?.percent)}
                          </td>
                          <td className="py-1.5 px-4 text-right font-mono">{fmtCurrency(demaisVal)}</td>
                        </tr>
                      )}
                    </>
                  );
                })()}

                {dreData.saidas.despesas_venda.despesa_operacional &&
                  Number(dreData.saidas.despesas_venda.despesa_operacional.valor) > 0 && (
                    <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                      <td className="py-2 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(-)</span>
                        Despesa Operacional
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">
                        {fmtPct(dreData.saidas.despesas_venda.despesa_operacional.percent)}
                      </td>
                      <td className="py-2 px-4 text-right text-text-primary font-mono">
                        {fmtCurrency(dreData.saidas.despesas_venda.despesa_operacional.valor)}
                      </td>
                    </tr>
                  )}

                <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                  <td className="py-2 px-8 flex items-center gap-2">
                    <span className="text-xs text-rose-600 font-bold">(-)</span>
                    Despesas Administrativas
                  </td>
                  <td className="py-2 px-4 text-right text-text-muted font-mono">
                    {fmtPct(dreData.saidas.despesas_venda.despesas_administrativas?.percent)}
                  </td>
                  <td className="py-2 px-4 text-right text-text-primary font-mono">
                    {fmtCurrency(dreData.saidas.despesas_venda.despesas_administrativas?.valor)}
                  </td>
                </tr>

                {(() => {
                  const totalDespesasVenda =
                    Number(dreData.saidas.despesas_venda.frete?.valor || 0) +
                    Number(dreData.saidas.despesas_venda.comissao?.valor || 0) +
                    Number(dreData.saidas.despesas_venda.comissao_dsr?.valor || 0) +
                    Number(dreData.saidas.despesas_venda.comissao_fgts?.valor || 0) +
                    Number(dreData.saidas.despesas_venda.comissao_inss?.valor || 0) +
                    Number(dreData.saidas.despesas_venda.comissao_demais?.valor || 0) +
                    Number(dreData.saidas.despesas_venda.despesa_operacional?.valor || 0) +
                    Number(dreData.saidas.despesas_venda.despesas_administrativas?.valor || 0);
                  return (
                    <tr className="font-semibold text-text-secondary bg-rose-500/5">
                      <td className="py-2 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(=)</span>
                        Total Despesas de Venda
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">-</td>
                      <td className="py-2 px-4 text-right text-rose-700 dark:text-rose-400 font-mono">
                        {fmtCurrency(totalDespesasVenda)}
                      </td>
                    </tr>
                  );
                })()}

                {/* Custos Operacionais (Recorrência) */}
                {dreData.header.is_rental && dreData.saidas.custos_operacionais && (
                  <>
                    <tr className="text-text-muted bg-bg-deep/15 text-xs font-bold uppercase tracking-wider">
                      <td className="py-1.5 px-6" colSpan={3}>
                        Custos Operacionais de Execução ({dreData.header.prazo_contrato_meses || 36} meses)
                      </td>
                    </tr>
                    <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                      <td className="py-2 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(-)</span>
                        Monitoramento
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">
                        {fmtPct(dreData.saidas.custos_operacionais.monitoramento.percent)}
                      </td>
                      <td className="py-2 px-4 text-right text-text-primary font-mono">
                        {fmtCurrency(dreData.saidas.custos_operacionais.monitoramento.valor)}
                      </td>
                    </tr>
                    <tr className="text-text-primary hover:bg-bg-deep/5 transition-colors">
                      <td className="py-2 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(-)</span>
                        Manutenção / Serviços Recorrentes Próprios
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">
                        {fmtPct(dreData.saidas.custos_operacionais.manutencao.percent)}
                      </td>
                      <td className="py-2 px-4 text-right text-text-primary font-mono">
                        {fmtCurrency(dreData.saidas.custos_operacionais.manutencao.valor)}
                      </td>
                    </tr>
                    {dreData.saidas.custos_operacionais.manutencao.detalhes?.map((detail, idx) => (
                      <tr key={idx} className="text-xs text-text-muted hover:bg-bg-deep/5 transition-colors">
                        <td className="py-1.5 pl-14 flex items-center gap-2">
                          <span className="text-rose-600/70 font-semibold">(-)</span>
                          Detalhe: {detail.tipo}
                        </td>
                        <td className="py-1.5 px-4 text-right font-mono">{fmtPct(detail.percent)}</td>
                        <td className="py-1.5 px-4 text-right font-mono">{fmtCurrency(detail.valor)}</td>
                      </tr>
                    ))}
                    <tr className="font-semibold text-text-secondary bg-rose-500/5">
                      <td className="py-2 px-8 flex items-center gap-2">
                        <span className="text-xs text-rose-600 font-bold">(=)</span>
                        Total Custos Operacionais
                      </td>
                      <td className="py-2 px-4 text-right text-text-muted font-mono">-</td>
                      <td className="py-2 px-4 text-right text-rose-700 dark:text-rose-400 font-mono">
                        {fmtCurrency(dreData.saidas.custos_operacionais.total)}
                      </td>
                    </tr>
                  </>
                )}

                {/* RESULTADO LÍQUIDO */}
                <tr
                  className={`font-extrabold text-base ${
                    Number(dreData.lucro_ebitda) >= 0
                      ? 'bg-emerald-500/10 text-emerald-800 dark:text-emerald-300'
                      : 'bg-rose-500/10 text-rose-800 dark:text-rose-300'
                  }`}
                >
                  <td className="py-3.5 px-4">(=) RESULTADO OPERACIONAL LÍQUIDO (EBITDA)</td>
                  <td className="py-3.5 px-4 text-right font-mono">{fmtPct(dreData.margem_liquida)}</td>
                  <td className="py-3.5 px-4 text-right font-mono">{fmtCurrency(dreData.lucro_ebitda)}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
