import { Fragment, useEffect, useRef, useState, useCallback } from 'react';
import { X, Printer, Loader2 } from 'lucide-react';
import { api } from '../../services/api';
import { useAuth } from '../../contexts/AuthContext';
import { DEFAULT_REPORT_CONFIG, type ReportPaperSize, type ReportPrintConfig } from './ReportConfigModal';

// ─── Types ────────────────────────────────────────────────────────────────────

interface AnalysisItem {
  id: string;
  sequencia: number;
  item_a_nome: string | null;
  qtd_a: number | null;
  vlr_unit_a: number | null;
  vlr_total_a: number | null;
  budget_a_id: string | null;
  kit_a_id?: string | null;
  item_b_nome: string | null;
  qtd_b: number | null;
  vlr_unit_b: number | null;
  vlr_total_b: number | null;
  budget_b_id: string | null;
  kit_b_id?: string | null;
  item_c_nome: string | null;
  qtd_c: number | null;
  vlr_unit_c: number | null;
  vlr_total_c: number | null;
  budget_c_id: string | null;
  kit_c_id?: string | null;
  melhor_solucao: string | null;
  diferenca_valor: number | null;
  diferenca_percentual: number | null;
}

interface KitItemDetail {
  id: string;
  descricao_item: string;
  quantidade_no_kit: number;
  product?: { nome?: string; codigo?: string } | null;
  own_service?: { nome_servico?: string } | null;
}

interface KitItemFinancialDetail {
  id?: string | null;
  venda_unitario_item?: number | null;
  venda_total_item?: number | null;
  custo_base_unitario_item?: number | null;
  custo_total_item_no_kit?: number | null;
}

interface KitDetail {
  id: string;
  nome_kit: string;
  tipo_contrato: string;
  prazo_contrato_meses?: number;
  fator_margem_locacao?: number | string | null;
  summary?: {
    custo_aquisicao_kit?: number | string | null;
    custo_aquisicao_total?: number | string | null;
  } | null;
  items: KitItemDetail[];
  item_summaries?: KitItemFinancialDetail[];
}

const MKP_FMT = (v: number | string | null | undefined) => {
  if (v == null || v === '') return '—';
  const n = Number(v);
  return Number.isFinite(n) ? `${n.toFixed(2).replace('.', ',')}x` : '—';
};

function getSolutionKitSummary(
  analise: Analysis,
  slot: 'A' | 'B' | 'C',
  kitsMap: Record<string, KitDetail>
): { costTotal: number; mkpText: string; isComodatoOrLocacao: boolean; prazoMeses: number } {
  const lower = slot.toLowerCase();
  let costTotal = 0;
  const mkps: string[] = [];
  let isComodatoOrLocacao = false;
  let prazoMeses = 0;
  for (const row of analise.items) {
    const kitId = row[`kit_${lower}_id` as keyof AnalysisItem] as string | null | undefined;
    if (!kitId) continue;
    const kit = kitsMap[kitId];
    if (!kit) continue;
    const qtd = Number(row[`qtd_${lower}` as keyof AnalysisItem] ?? 1);
    const custoKit = Number(kit.summary?.custo_aquisicao_kit ?? kit.summary?.custo_aquisicao_total ?? 0);
    costTotal += custoKit * qtd;
    if (kit.fator_margem_locacao != null) {
      const m = MKP_FMT(kit.fator_margem_locacao);
      if (!mkps.includes(m)) mkps.push(m);
    }
    if (kit.tipo_contrato === 'COMODATO' || kit.tipo_contrato === 'LOCACAO') {
      isComodatoOrLocacao = true;
      if ((kit.prazo_contrato_meses || 0) > prazoMeses) {
        prazoMeses = Number(kit.prazo_contrato_meses || 0);
      }
    }
  }
  return {
    costTotal,
    mkpText: mkps.length > 0 ? mkps.join(' / ') : '—',
    isComodatoOrLocacao,
    prazoMeses,
  };
}

interface Analysis {
  id: string;
  titulo: string;
  tipo_analise: string;
  nome_solucao_a: string | null;
  nome_solucao_b: string | null;
  nome_solucao_c: string | null;
  criado_por_nome: string | null;
  created_at: string;
  updated_at: string;
  items: AnalysisItem[];
}

interface CompanyInfo {
  nome: string;
  logoBase64: string | null;
}

interface Props {
  isOpen: boolean;
  onClose: () => void;
  /** Pass full analysis object (from form) OR just the id (from list — will fetch) */
  analise: Analysis | null;
  analiseId?: string;
  config?: ReportPrintConfig;
}

// ─── Formatters ───────────────────────────────────────────────────────────────

const QTD_FMT = (v: number | null | undefined) => {
  if (v == null) return '—';
  const n = Number(v);
  return Number.isInteger(n) ? String(n) : n.toLocaleString('pt-BR', { maximumFractionDigits: 4 });
};

const BRL = (v: number | null | undefined) =>
  v != null
    ? new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(v))
    : '—';

const PCT = (v: number | null | undefined) =>
  v != null ? `${Number(v).toFixed(2)}%` : '—';

const fmtDate = (iso: string) =>
  new Date(iso).toLocaleDateString('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

// ─── Helpers ──────────────────────────────────────────────────────────────────

/** Parse "[SKU-001]Camera Bullet..." → { code, name }.
 *  Gracefully falls back for legacy entries without the [code] prefix. */
function parseItemNome(raw: string | null): { code: string | null; name: string } {
  if (!raw) return { code: null, name: '' };
  const match = raw.match(/^\[([^\]]+)\](.+)$/);
  if (match) return { code: match[1], name: match[2] };
  return { code: null, name: raw };
}

/** Fetch image URL and return its base64 data URI. */
async function toBase64(url: string): Promise<string | null> {
  try {
    const response = await fetch(url, { mode: 'cors' });
    if (!response.ok) return null;
    const blob = await response.blob();
    return await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(reader.result as string);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}

/** Resolve which solutions have at least one item for a given slot. */
function activeSolutions(items: AnalysisItem[]): Set<'A' | 'B' | 'C'> {
  const active = new Set<'A' | 'B' | 'C'>();
  for (const item of items) {
    if (item.item_a_nome) active.add('A');
    if (item.item_b_nome) active.add('B');
    if (item.item_c_nome) active.add('C');
  }
  return active;
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function ReportHeader({
  company,
  analise,
  userName,
  generatedAt,
}: {
  company: CompanyInfo;
  analise: Analysis;
  userName: string;
  generatedAt: string;
}) {
  const tipoLabel: Record<string, string> = {
    REVENDA: 'Revenda',
    LOCACAO: 'Locação / Comodato',
    KITS: 'Entre Kits Lançados',
    KITS_VENDA: 'Kits — Venda',
    KITS_LOCACAO: 'Kits — Locação / Comodato',
    KITS_INSTALACAO: 'Kits — Instalação',
  };

  return (
    <div className="report-header">
      {/* Company branding row */}
      <div className="report-branding">
        {company.logoBase64 ? (
          <img src={company.logoBase64} alt={company.nome} className="report-logo" />
        ) : (
          <div className="report-logo-placeholder">{company.nome.slice(0, 2).toUpperCase()}</div>
        )}
        <div className="report-company-info">
          <div className="report-company-name">{company.nome}</div>
          <div className="report-doc-title">Relatório de Análise de Produto / Solução</div>
        </div>
      </div>

      {/* Metadata row */}
      <div className="report-meta-row">
        <div className="report-meta-item">
          <span className="report-meta-label">Análise</span>
          <span className="report-meta-value">{analise.titulo}</span>
        </div>
        <div className="report-meta-item">
          <span className="report-meta-label">Tipo</span>
          <span className="report-meta-value">{tipoLabel[analise.tipo_analise] ?? analise.tipo_analise}</span>
        </div>
        <div className="report-meta-item">
          <span className="report-meta-label">Emitido em</span>
          <span className="report-meta-value">{generatedAt}</span>
        </div>
        <div className="report-meta-item">
          <span className="report-meta-label">Emitido por</span>
          <span className="report-meta-value">{userName}</span>
        </div>
      </div>
    </div>
  );
}

function AnalysisHeader({
  active,
  nomes,
}: {
  analise: Analysis;
  active: Set<'A' | 'B' | 'C'>;
  nomes: Record<string, string>;
}) {
  const slots = (['A', 'B', 'C'] as const).filter((s) => active.has(s));
  if (slots.length === 0) return null;

  return (
    <div className="report-section">
      <div className="report-section-title">Soluções Comparadas</div>
      <div className="report-solutions-row">
        {slots.map((s) => (
          <div key={s} className="report-solution-badge">
            <span className="report-solution-letter">
              Solução {s}
            </span>
            <span className="report-solution-name">{nomes[s]}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ComparativeGrid({
  analise,
  active,
  nomes,
  isKitsAnalysis,
  kitsMap,
}: {
  analise: Analysis;
  active: Set<'A' | 'B' | 'C'>;
  nomes: Record<string, string>;
  isKitsAnalysis: boolean;
  kitsMap: Record<string, KitDetail>;
}) {
  const slots = (['A', 'B', 'C'] as const).filter((s) => active.has(s));

  // Totals per active solution
  const totals: Record<string, number> = {
    A: analise.items.reduce((s, i) => s + (Number(i.vlr_total_a) || 0), 0),
    B: analise.items.reduce((s, i) => s + (Number(i.vlr_total_b) || 0), 0),
    C: analise.items.reduce((s, i) => s + (Number(i.vlr_total_c) || 0), 0),
  };

  type SlotKey = 'A' | 'B' | 'C';
  const getValue = <T,>(item: AnalysisItem, slot: SlotKey, field: 'nome' | 'qtd' | 'vlr_unit' | 'vlr_total'): T => {
    const map: Record<SlotKey, Record<string, keyof AnalysisItem>> = {
      A: { nome: 'item_a_nome', qtd: 'qtd_a', vlr_unit: 'vlr_unit_a', vlr_total: 'vlr_total_a' },
      B: { nome: 'item_b_nome', qtd: 'qtd_b', vlr_unit: 'vlr_unit_b', vlr_total: 'vlr_total_b' },
      C: { nome: 'item_c_nome', qtd: 'qtd_c', vlr_unit: 'vlr_unit_c', vlr_total: 'vlr_total_c' },
    };
    return item[map[slot][field]] as T;
  };

  // Proportional column widths so 1, 2, or 3 solutions + Resultado always fit 100% of page width
  const colWidths =
    slots.length === 3
      ? { item: '9.9%', qtd: '3.1%', unit: '6.6%', total: '6.6%', best: '8.4%', diffVal: '7%', diffPct: '6%' }
      : slots.length === 2
      ? { item: '17.5%', qtd: '5%', unit: '8.5%', total: '8.5%', best: '8%', diffVal: '7%', diffPct: '6%' }
      : { item: '41%', qtd: '8%', unit: '13%', total: '13%', best: '9%', diffVal: '8.5%', diffPct: '7.5%' };

  return (
    <div className="report-section">
      <div className="report-section-title">Grid Comparativa</div>
      <table className={`report-table ${slots.length >= 3 ? 'report-table-compact' : ''}`}>
        <colgroup>
          {slots.map((s) => (
            <Fragment key={`cg-${s}`}>
              <col style={{ width: colWidths.item }} />
              <col style={{ width: colWidths.qtd }} />
              <col style={{ width: colWidths.unit }} />
              <col style={{ width: colWidths.total }} />
            </Fragment>
          ))}
          <col style={{ width: colWidths.best }} />
          <col style={{ width: colWidths.diffVal }} />
          <col style={{ width: colWidths.diffPct }} />
        </colgroup>
        <thead>
          <tr>
            {slots.map((s) => (
              <th key={s} colSpan={4} className="report-th report-th-solution">
                {nomes[s]}
              </th>
            ))}
            <th colSpan={3} className="report-th report-th-result">
              Resultado
            </th>
          </tr>
          <tr>
            {slots.map((s) => (
              <Fragment key={`hdr-${s}`}>
                <th className="report-th report-th-sub report-th-left">Item</th>
                <th className="report-th report-th-sub report-th-center">Qtd</th>
                <th className="report-th report-th-sub report-th-right">Vlr Unit</th>
                <th className="report-th report-th-sub report-th-right">Vlr Total</th>
              </Fragment>
            ))}
            <th className="report-th report-th-sub report-th-center">Melhor</th>
            <th className="report-th report-th-sub report-th-right">Diferença R$</th>
            <th className="report-th report-th-sub report-th-right">Diferença %</th>
          </tr>
        </thead>
        <tbody>
          {analise.items.map((item) => {
            const isTie = item.melhor_solucao === 'EMPATE';
            const bestLabel =
              item.melhor_solucao === 'EMPATE'
                ? 'Empate'
                : item.melhor_solucao
                ? nomes[item.melhor_solucao] || `Sol. ${item.melhor_solucao}`
                : '—';
            return (
              <tr key={item.id} className="report-tr">
                {slots.map((s) => {
                  const nome = getValue<string | null>(item, s, 'nome');
                  const qtd = getValue<number | null>(item, s, 'qtd');
                  const vlrUnit = getValue<number | null>(item, s, 'vlr_unit');
                  const vlrTotal = getValue<number | null>(item, s, 'vlr_total');
                  const isBest = item.melhor_solucao === s;
                  const cellCls = isBest
                    ? 'report-td report-td-best'
                    : isTie && nome
                    ? 'report-td report-td-tie'
                    : 'report-td';
                  return nome ? (
                    <Fragment key={`cell-${s}`}>
                      <td className={`${cellCls} report-td-left`}>
                        {(() => {
                          const { code, name } = parseItemNome(nome);
                          return (
                            <>
                              {code && (
                                <span className="report-item-code">{code}</span>
                              )}
                              <span>{name}</span>
                            </>
                          );
                        })()}
                      </td>
                      <td className={`${cellCls} report-td-center`}>{QTD_FMT(qtd)}</td>
                      <td className={`${cellCls} report-td-right report-td-nowrap`}>{BRL(vlrUnit)}</td>
                      <td className={`${cellCls} report-td-right report-td-bold report-td-nowrap`}>{BRL(vlrTotal)}</td>
                    </Fragment>
                  ) : (
                    <td key={`${s}-empty`} colSpan={4} className="report-td report-td-center report-td-muted">—</td>
                  );
                })}
                {/* Resultado */}
                {item.melhor_solucao ? (
                  <>
                    <td className="report-td report-td-center">
                      <span className={isTie ? 'report-badge-tie' : 'report-badge-best'}>
                        {bestLabel}
                      </span>
                    </td>
                    <td className="report-td report-td-right report-td-diff report-td-nowrap">{BRL(item.diferenca_valor)}</td>
                    <td className="report-td report-td-right report-td-diff report-td-nowrap">{PCT(item.diferenca_percentual)}</td>
                  </>
                ) : (
                  <td colSpan={3} className="report-td report-td-center report-td-muted">Sem comparação</td>
                )}
              </tr>
            );
          })}
        </tbody>
        <tfoot>
          {isKitsAnalysis ? (
            <>
              <tr className="report-tfoot-subrow">
                {slots.map((s) => {
                  const { costTotal, mkpText } = getSolutionKitSummary(analise, s, kitsMap);
                  return (
                    <Fragment key={`foot-cost-${s}`}>
                      <td colSpan={3} className="report-td report-tfoot-sublabel">
                        Total Custo (MKP: {mkpText})
                      </td>
                      <td className="report-td report-td-right report-tfoot-subtotal report-td-nowrap">
                        {BRL(costTotal)}
                      </td>
                    </Fragment>
                  );
                })}
                <td colSpan={3} className="report-td" />
              </tr>
              <tr className="report-tfoot-row">
                {slots.map((s) => (
                  <Fragment key={`foot-sale-${s}`}>
                    <td colSpan={3} className="report-td report-tfoot-label">
                      Total Venda
                    </td>
                    <td className="report-td report-td-right report-tfoot-total report-td-nowrap">
                      {BRL(totals[s])}
                    </td>
                  </Fragment>
                ))}
                <td colSpan={3} className="report-td" />
              </tr>
            </>
          ) : (
            <tr className="report-tfoot-row">
              {slots.map((s, idx) => (
                <Fragment key={`foot-${s}`}>
                  <td colSpan={3} className="report-td report-tfoot-label">
                    {idx === 0 ? 'Total' : ''}
                  </td>
                  <td className="report-td report-td-right report-tfoot-total report-td-nowrap">
                    {BRL(totals[s])}
                  </td>
                </Fragment>
              ))}
              <td colSpan={3} className="report-td" />
            </tr>
          )}
        </tfoot>
      </table>
    </div>
  );
}

function AnalyticalKitsGrid({
  analise,
  active,
  nomes,
  kitsMap,
  config,
}: {
  analise: Analysis;
  active: Set<'A' | 'B' | 'C'>;
  nomes: Record<string, string>;
  kitsMap: Record<string, KitDetail>;
  config: ReportPrintConfig;
}) {
  const slots = (['A', 'B', 'C'] as const).filter((s) => active.has(s));
  if (slots.length === 0) return null;

  const { mostrarCustos, mostrarApenasCusto } = config;
  const showCustoCol = mostrarApenasCusto || mostrarCustos;
  const showVendaCols = !mostrarApenasCusto;

  const totals: Record<string, number> = {
    A: analise.items.reduce((s, i) => s + (Number(i.vlr_total_a) || 0), 0),
    B: analise.items.reduce((s, i) => s + (Number(i.vlr_total_b) || 0), 0),
    C: analise.items.reduce((s, i) => s + (Number(i.vlr_total_c) || 0), 0),
  };

  return (
    <div className="report-section">
      <div className="report-section-title">
        {mostrarApenasCusto ? 'Composição Analítica dos Kits (Custos)' : 'Composição Analítica dos Kits'}
      </div>
      <div
        className="report-analytical-grid"
        style={{ gridTemplateColumns: `repeat(${slots.length}, minmax(0, 1fr))` }}
      >
        {slots.map((s) => {
          const lower = s.toLowerCase();
          const entries = analise.items
            .map((row) => {
              const kitId = row[`kit_${lower}_id` as keyof AnalysisItem] as string | null | undefined;
              const nomeRaw = row[`item_${lower}_nome` as keyof AnalysisItem] as string | null;
              const qtd = Number(row[`qtd_${lower}` as keyof AnalysisItem] ?? 1);
              const vlrTotal = Number(row[`vlr_total_${lower}` as keyof AnalysisItem] ?? 0);
              const kit = kitId ? kitsMap[kitId] : undefined;
              return nomeRaw ? { rowId: row.id, kitId, nomeRaw, qtd, vlrTotal, kit } : null;
            })
            .filter(Boolean) as {
              rowId: string;
              kitId?: string | null;
              nomeRaw: string;
              qtd: number;
              vlrTotal: number;
              kit?: KitDetail;
            }[];

          return (
            <div key={s} className="report-analytical-col">
              <div className="report-analytical-sol-header">
                <span>Solução {s}: {nomes[s]}</span>
              </div>

              <div className="report-analytical-body">
                {entries.map((entry) => {
                  const { name: fallbackName } = parseItemNome(entry.nomeRaw);
                  const kitTitle = entry.kit?.nome_kit || fallbackName;
                  const kitItems = entry.kit?.items || [];
                  const summaries = entry.kit?.item_summaries || [];

                  return (
                    <div key={entry.rowId} className="report-analytical-kit-block">
                      <div className="report-analytical-kit-title">
                        <span>{kitTitle}</span>
                        {entry.qtd !== 1 && (
                          <span className="report-analytical-kit-qty">Qtd Kit: {QTD_FMT(entry.qtd)}</span>
                        )}
                      </div>

                      {kitItems.length > 0 ? (
                        <table className="report-analytical-table">
                          <colgroup>
                            {mostrarApenasCusto ? (
                              <>
                                <col style={{ width: '48%' }} />
                                <col style={{ width: '20%' }} />
                                <col style={{ width: '12%' }} />
                                <col style={{ width: '20%' }} />
                              </>
                            ) : showCustoCol ? (
                              <>
                                <col style={{ width: '36%' }} />
                                <col style={{ width: '18%' }} />
                                <col style={{ width: '18%' }} />
                                <col style={{ width: '10%' }} />
                                <col style={{ width: '18%' }} />
                              </>
                            ) : (
                              <>
                                <col style={{ width: '48%' }} />
                                <col style={{ width: '20%' }} />
                                <col style={{ width: '12%' }} />
                                <col style={{ width: '20%' }} />
                              </>
                            )}
                          </colgroup>
                          <thead>
                            <tr>
                              <th className="report-th report-th-sub report-th-left">Produto / Serviço</th>
                              {showCustoCol && (
                                <th className="report-th report-th-sub report-th-right">Custo unit.</th>
                              )}
                              {showVendaCols && (
                                <th className="report-th report-th-sub report-th-right">Venda unit.</th>
                              )}
                              <th className="report-th report-th-sub report-th-center">QTD</th>
                              <th className="report-th report-th-sub report-th-right">
                                {mostrarApenasCusto ? 'Custo total' : 'Venda total'}
                              </th>
                            </tr>
                          </thead>
                          <tbody>
                            {kitItems.map((ki, idx) => {
                              const fin =
                                summaries.find((x) => x.id && ki.id && x.id === ki.id) ||
                                summaries[idx];
                              const itemName =
                                ki.descricao_item ||
                                ki.product?.nome ||
                                ki.own_service?.nome_servico ||
                                'Item';
                              const itemQty = Number(ki.quantidade_no_kit ?? 1);
                              const custoUnit = Number(fin?.custo_base_unitario_item ?? 0);
                              const custoTotal = Number(fin?.custo_total_item_no_kit ?? itemQty * custoUnit);
                              const rawVendaUnit = Number(fin?.venda_unitario_item ?? 0);
                              const vendaUnit = rawVendaUnit > 0 ? rawVendaUnit : custoUnit;
                              const vendaTotal = itemQty * vendaUnit;

                              return (
                                <tr key={ki.id || idx} className="report-tr">
                                  <td className="report-td report-td-left">{itemName}</td>
                                  {showCustoCol && (
                                    <td className="report-td report-td-right report-td-nowrap">{BRL(custoUnit)}</td>
                                  )}
                                  {showVendaCols && (
                                    <td className="report-td report-td-right report-td-nowrap">{BRL(vendaUnit)}</td>
                                  )}
                                  <td className="report-td report-td-center">{QTD_FMT(itemQty)}</td>
                                  <td className="report-td report-td-right report-td-bold report-td-nowrap">
                                    {mostrarApenasCusto ? BRL(custoTotal) : BRL(vendaTotal)}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      ) : (
                        <div className="report-analytical-empty">
                          Sem itens detalhados cadastrados neste kit.
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* Synchronized footer row so all solutions' totals always align horizontally */}
      <div
        className="report-analytical-footers-grid"
        style={{ gridTemplateColumns: `repeat(${slots.length}, minmax(0, 1fr))` }}
      >
        {slots.map((s) => {
          const { costTotal, mkpText, isComodatoOrLocacao, prazoMeses } = getSolutionKitSummary(analise, s, kitsMap);
          return (
            <div key={`footer-${s}`} className="report-analytical-col-footer">
              <div className={`report-analytical-footer-row ${mostrarApenasCusto ? 'report-analytical-footer-total' : ''}`}>
                <span>Total de Custo</span>
                <span className={mostrarApenasCusto ? 'report-tfoot-total' : ''}>{BRL(costTotal)}</span>
              </div>
              {!mostrarApenasCusto && (
                <>
                  <div className="report-analytical-footer-row">
                    <span>MKP do Kit</span>
                    <span>{mkpText}</span>
                  </div>
                  <div className="report-analytical-footer-row report-analytical-footer-total">
                    <span>
                      {isComodatoOrLocacao && prazoMeses > 0
                        ? `Total de Venda (Mensalidade · ${prazoMeses} meses)`
                        : isComodatoOrLocacao
                        ? 'Total de Venda (Mensalidade)'
                        : 'Total de Venda'}
                    </span>
                    <span className="report-tfoot-total">
                      {BRL(totals[s])}
                      {isComodatoOrLocacao ? '/mês' : ''}
                    </span>
                  </div>
                </>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function FinalResult({
  analise,
  active,
  nomes,
  onlyCost,
  isKitsAnalysis,
  kitsMap,
}: {
  analise: Analysis;
  active: Set<'A' | 'B' | 'C'>;
  nomes: Record<string, string>;
  onlyCost: boolean;
  isKitsAnalysis: boolean;
  kitsMap: Record<string, KitDetail>;
}) {
  const totals: [string, number, boolean, number][] = (['A', 'B', 'C'] as const)
    .filter((s) => active.has(s))
    .map((s): [string, number, boolean, number] => {
      const kitSummary = isKitsAnalysis ? getSolutionKitSummary(analise, s, kitsMap) : null;
      if (onlyCost && kitSummary) {
        return [s, kitSummary.costTotal, false, 0];
      }
      const total = analise.items.reduce((acc, i) => {
        const key = `vlr_total_${s.toLowerCase()}` as keyof AnalysisItem;
        return acc + (Number(i[key]) || 0);
      }, 0);
      return [s, total, Boolean(kitSummary?.isComodatoOrLocacao), kitSummary?.prazoMeses || 0];
    })
    .filter(([, v]): boolean => (v as number) > 0);

  if (totals.length < 2) return null;

  const min = totals.reduce((a, b) => (b[1] < a[1] ? b : a));

  return (
    <div className="report-section">
      <div className="report-section-title">
        {onlyCost ? 'Resultado Final (Menor Custo)' : 'Resultado Final'}
      </div>
      <div className="report-result-cards">
        {totals.map(([sol, total, isMensal, prazoMeses]) => {
          const isBest = sol === min[0];
          return (
            <div key={sol} className={isBest ? 'report-result-card report-result-card-best' : 'report-result-card'}>
              <div className="report-result-card-label">
                {nomes[sol]}
                {isBest && (
                  <span className="report-result-best-tag">
                    {onlyCost ? ' — MENOR CUSTO' : ' — MELHOR'}
                  </span>
                )}
              </div>
              <div className={`report-result-total ${isBest ? 'report-result-total-best' : ''}`}>
                {BRL(total)}
                {isMensal && !onlyCost ? '/mês' : ''}
              </div>
              {isMensal && !onlyCost && prazoMeses > 0 && (
                <div className="report-result-saving" style={{ color: '#475569' }}>
                  Contrato previsto: {prazoMeses} meses
                </div>
              )}
              {isBest &&
                totals
                  .filter(([s]) => s !== sol)
                  .map(([s, t]) => (
                    <div key={s} className="report-result-saving">
                      Economia vs {nomes[s]}: {BRL(t - total)} ({PCT(((t - total) / t) * 100)})
                    </div>
                  ))}
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ─── Print Styles (injected once) ─────────────────────────────────────────────

const PRINT_STYLE_ID = 'cerberus-print-report-styles';
const PRINT_PAGE_STYLE_ID = 'cerberus-print-page-size-style';

function applyPrintPageSize(paperSize: ReportPaperSize) {
  let style = document.getElementById(PRINT_PAGE_STYLE_ID) as HTMLStyleElement | null;
  if (!style) {
    style = document.createElement('style');
    style.id = PRINT_PAGE_STYLE_ID;
    document.head.appendChild(style);
  }
  const margin = paperSize === 'A3' ? '12mm 14mm' : '10mm 12mm';
  style.textContent = `@media print { @page { size: ${paperSize} landscape; margin: ${margin}; } }`;
}

function injectPrintStyles() {
  if (document.getElementById(PRINT_STYLE_ID)) return;
  const style = document.createElement('style');
  style.id = PRINT_STYLE_ID;
  style.textContent = `
    /* ── Screen preview inside modal ── */
    .print-report-scroll {
      font-family: 'Inter', 'Segoe UI', Arial, sans-serif;
      font-size: 11px;
      color: #1a1a2e;
      background: #fff;
      padding: 20px 22px;
      line-height: 1.45;
      width: 100%;
      box-sizing: border-box;
      overflow-x: hidden;
    }

    /* Header */
    .report-header { margin-bottom: 18px; border-bottom: 2px solid #e2e8f0; padding-bottom: 14px; }
    .report-branding { display: flex; align-items: center; gap: 14px; margin-bottom: 12px; }
    .report-logo { height: 52px; max-width: 160px; object-fit: contain; }
    .report-logo-placeholder {
      width: 52px; height: 52px; background: #0f4c75; border-radius: 6px;
      color: #fff; font-size: 18px; font-weight: 800;
      display: flex; align-items: center; justify-content: center; flex-shrink: 0;
    }
    .report-company-name { font-size: 15px; font-weight: 800; color: #0f4c75; line-height: 1.2; }
    .report-doc-title { font-size: 11px; color: #64748b; font-weight: 500; margin-top: 2px; }
    .report-meta-row { display: flex; gap: 20px; flex-wrap: wrap; }
    .report-meta-item { display: flex; flex-direction: column; gap: 1px; }
    .report-meta-label { font-size: 9px; text-transform: uppercase; letter-spacing: .05em; color: #94a3b8; font-weight: 600; }
    .report-meta-value { font-size: 11px; font-weight: 600; color: #1e293b; }

    /* Sections */
    .report-section { margin-bottom: 18px; }
    .report-section-title {
      font-size: 9px; text-transform: uppercase; letter-spacing: .08em;
      font-weight: 700; color: #0f4c75;
      border-left: 3px solid #0f4c75; padding-left: 8px;
      margin-bottom: 10px;
    }

    /* Solutions badges */
    .report-solutions-row { display: flex; gap: 12px; flex-wrap: wrap; }
    .report-solution-badge {
      border: 1.5px solid #cbd5e1; border-radius: 6px; padding: 6px 12px;
      display: flex; flex-direction: column; gap: 2px; min-width: 140px;
    }
    .report-solution-letter { font-size: 9px; text-transform: uppercase; color: #64748b; font-weight: 700; }
    .report-solution-name { font-size: 12px; font-weight: 700; color: #1e293b; }

    /* Table */
    .report-table { width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 9.5px; }
    .report-table-compact { font-size: 8.5px; }
    .report-table-compact .report-th { padding: 4px 3px; font-size: 7.5px; }
    .report-table-compact .report-td { padding: 3.5px 3px; font-size: 8px; }
    .report-table-compact .report-tfoot-total { font-size: 8.5px; }
    .report-th {
      background: #f1f5f9; color: #475569;
      padding: 5px 5px; font-weight: 700; font-size: 8.5px;
      text-transform: uppercase; letter-spacing: .03em;
      border: 1px solid #e2e8f0;
      word-break: break-word;
    }
    .report-th-solution { background: #0f4c75; color: #fff; text-align: left; }
    .report-th-result { background: #1e293b; color: #fff; text-align: center; }
    .report-th-sub { background: #f8fafc; white-space: nowrap; word-break: normal; }
    .report-th-left { text-align: left; }
    .report-th-center { text-align: center; }
    .report-th-right { text-align: right; }
    .report-td { padding: 4px 5px; border: 1px solid #e2e8f0; vertical-align: top; word-wrap: break-word; overflow-wrap: break-word; }
    .report-td-left { text-align: left; white-space: normal; word-break: break-word; line-height: 1.3; vertical-align: top; }
    .report-td-center { text-align: center; }
    .report-td-right { text-align: right; font-variant-numeric: tabular-nums; }
    .report-td-nowrap { white-space: nowrap; }
    .report-td-bold { font-weight: 700; }
    .report-td-muted { color: #94a3b8; font-style: italic; }
    .report-item-code {
      display: inline-block; margin-bottom: 2px; margin-right: 4px;
      padding: 1px 4px; border-radius: 3px;
      font-size: 7.5px; font-family: 'Courier New', monospace; font-weight: 700;
      background: #f1f5f9; color: #64748b; border: 1px solid #e2e8f0;
      letter-spacing: .02em; max-width: 100%; word-break: break-all;
    }
    .report-td-diff { color: #dc2626; font-weight: 600; }
    .report-td-best { background: #f0fdf4; }
    .report-td-tie { background: #fffbeb; }
    .report-tr:nth-child(even) .report-td { background-color: #fafafa; }
    .report-tr:nth-child(even) .report-td-best { background: #f0fdf4; }
    .report-tr:nth-child(even) .report-td-tie { background: #fffbeb; }
    .report-tfoot-row .report-td { background: #f1f5f9 !important; border-top: 2px solid #cbd5e1; }
    .report-tfoot-subrow .report-td { background: #f8fafc !important; border-top: 1px solid #cbd5e1; }
    .report-tfoot-label { font-weight: 700; color: #1e293b; font-size: 9.5px; }
    .report-tfoot-sublabel { font-weight: 600; color: #475569; font-size: 8.5px; }
    .report-tfoot-subtotal { font-weight: 700; color: #334155; font-size: 9px; font-variant-numeric: tabular-nums; }
    .report-tfoot-total { font-weight: 800; color: #0f4c75; font-size: 10px; font-variant-numeric: tabular-nums; }
    .report-badge-best {
      display: inline-block; max-width: 100%; white-space: normal; word-break: break-word;
      background: #dcfce7; color: #166534; padding: 2px 5px;
      border-radius: 6px; font-size: 8px; font-weight: 700; line-height: 1.25;
    }
    .report-badge-tie {
      display: inline-block; max-width: 100%; white-space: normal; word-break: break-word;
      background: #fef3c7; color: #92400e; padding: 2px 5px;
      border-radius: 6px; font-size: 8px; font-weight: 700; line-height: 1.25;
    }

    /* Analytical Kits Grid */
    .report-analytical-grid {
      display: grid; gap: 10px; width: 100%; align-items: stretch; margin-bottom: 8px;
    }
    .report-analytical-footers-grid {
      display: grid; gap: 10px; width: 100%; align-items: stretch;
    }
    .report-analytical-col {
      display: flex; flex-direction: column;
      border: 1px solid #cbd5e1; border-radius: 6px; overflow: hidden; background: #fff;
      min-width: 0;
    }
    .report-analytical-sol-header {
      background: #0f4c75; color: #fff; padding: 6px 8px;
      font-size: 9.5px; font-weight: 700; word-break: break-word;
    }
    .report-analytical-body {
      flex: 1; display: flex; flex-direction: column; gap: 8px; padding: 6px;
    }
    .report-analytical-kit-block {
      border: 1px solid #e2e8f0; border-radius: 4px; overflow: hidden;
    }
    .report-analytical-kit-title {
      background: #f8fafc; border-bottom: 1px solid #e2e8f0;
      padding: 4px 6px; font-size: 8.5px; font-weight: 700; color: #1e293b;
      display: flex; justify-content: space-between; align-items: center; gap: 4px;
      word-break: break-word;
    }
    .report-analytical-kit-qty {
      font-size: 7.5px; background: #e0f2fe; color: #0369a1;
      padding: 1px 5px; border-radius: 4px; white-space: nowrap; flex-shrink: 0;
    }
    .report-analytical-table {
      width: 100%; table-layout: fixed; border-collapse: collapse; font-size: 8px;
    }
    .report-analytical-table .report-th { padding: 3px 4px; font-size: 7.5px; }
    .report-analytical-table .report-td { padding: 3px 4px; font-size: 8px; }
    .report-analytical-empty {
      padding: 8px; font-size: 8px; color: #94a3b8; font-style: italic; text-align: center;
    }
    .report-analytical-col-footer {
      background: #f1f5f9; border: 1px solid #cbd5e1; border-top: 2px solid #cbd5e1;
      border-radius: 6px;
      padding: 6px 8px; display: flex; flex-direction: column; gap: 3px;
      font-size: 8.5px; font-weight: 600; color: #334155;
      min-width: 0;
    }
    .report-analytical-footer-row {
      display: flex; justify-content: space-between; align-items: center; gap: 8px;
      font-variant-numeric: tabular-nums;
    }
    .report-analytical-footer-total {
      border-top: 1px solid #cbd5e1; padding-top: 3px; margin-top: 1px;
      font-weight: 700; color: #1e293b; font-size: 9px;
    }

    /* Result cards */
    .report-result-cards { display: flex; gap: 12px; flex-wrap: wrap; }
    .report-result-card {
      flex: 1; min-width: 120px; border: 1.5px solid #e2e8f0;
      border-radius: 8px; padding: 10px 14px;
    }
    .report-result-card-best { border-color: #86efac; background: #f0fdf4; }
    .report-result-card-label { font-size: 10px; font-weight: 700; color: #475569; margin-bottom: 4px; }
    .report-result-best-tag { color: #16a34a; font-weight: 800; }
    .report-result-total { font-size: 18px; font-weight: 800; color: #1e293b; font-variant-numeric: tabular-nums; }
    .report-result-total-best { color: #15803d; }
    .report-result-saving { font-size: 9px; color: #16a34a; margin-top: 3px; }

    /* Footer */
    .report-footer {
      margin-top: 20px; border-top: 1px solid #e2e8f0; padding-top: 8px;
      font-size: 9px; color: #94a3b8; display: flex; justify-content: space-between;
    }

    /* ── @media print ── */
    @media print {
      /* Reset root scroll/viewport locks so multi-page reports paginate cleanly */
      html, body {
        height: auto !important;
        overflow: visible !important;
        margin: 0 !important;
        padding: 0 !important;
        background: #fff !important;
      }

      /* Hide everything except the print report */
      body > * { display: none !important; }
      #cerberus-print-root {
        display: block !important;
        position: static !important;
        width: 100% !important;
        height: auto !important;
        overflow: visible !important;
        background: #fff !important;
        padding: 0 !important;
        margin: 0 !important;
      }

      /* Landscape: use the full printable width, keep font compact */
      .print-report-scroll {
        padding: 0 !important;
        font-size: 9px;
        width: 100% !important;
        overflow: visible !important;
      }

      /* A3 Landscape proportional scale: keeps crisp readability across 392mm printable width */
      .print-report-scroll.report-paper-a3 {
        font-size: 11px;
      }
      .print-report-scroll.report-paper-a3 .report-th { padding: 4px 5px; font-size: 9px; }
      .print-report-scroll.report-paper-a3 .report-td { padding: 4px 5px; font-size: 9.5px; }
      .print-report-scroll.report-paper-a3 .report-analytical-sol-header { font-size: 11px; padding: 7px 10px; }
      .print-report-scroll.report-paper-a3 .report-analytical-kit-title { font-size: 10px; padding: 5px 8px; }
      .print-report-scroll.report-paper-a3 .report-analytical-table .report-th { font-size: 9px; padding: 4px 6px; }
      .print-report-scroll.report-paper-a3 .report-analytical-table .report-td { font-size: 9.5px; padding: 4px 6px; }
      .print-report-scroll.report-paper-a3 .report-analytical-col-footer { font-size: 10px; padding: 7px 10px; }
      .print-report-scroll.report-paper-a3 .report-analytical-footer-total { font-size: 11px; }
      .print-report-scroll.report-paper-a3 .report-result-total { font-size: 20px; }

      /* Tighter cells so 15 columns fit in A4 without overflow */
      .report-th { padding: 3px 3px; font-size: 7.5px; }
      .report-td { padding: 3px 3px; font-size: 8px; }
      .report-table-compact .report-th { padding: 2.5px 2px; font-size: 7px; }
      .report-table-compact .report-td { padding: 2.5px 2px; font-size: 7.5px; }
      .report-tfoot-total { font-size: 8.5px; }
      .report-analytical-sol-header { background: #0f4c75 !important; color: #fff !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .report-analytical-kit-title { background: #f8fafc !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .report-analytical-col-footer { background: #f1f5f9 !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }

      /* Compact header */
      .report-logo { height: 40px; }
      .report-logo-placeholder { width: 40px; height: 40px; font-size: 14px; }
      .report-company-name { font-size: 13px; }
      .report-section { margin-bottom: 10px; }

      /* Multi-page flow rules: avoid clipping long analytical kits or tables */
      .report-table { page-break-inside: auto; break-inside: auto; }
      .report-table thead { display: table-header-group; }
      .report-analytical-table { page-break-inside: auto; break-inside: auto; }
      .report-analytical-table thead { display: table-header-group; }
      .report-tr, .report-analytical-table tr, .report-analytical-footer-row {
        page-break-inside: avoid; break-inside: avoid;
      }
      .report-section { page-break-inside: auto; break-inside: auto; }
      .report-section-title, .report-analytical-sol-header, .report-analytical-kit-title {
        page-break-after: avoid; break-after: avoid;
      }
      .report-analytical-grid {
        display: table !important;
        width: 100% !important;
        table-layout: fixed !important;
        border-spacing: 8px 0 !important;
        margin-bottom: 6px !important;
      }
      .report-analytical-footers-grid {
        display: table !important;
        width: 100% !important;
        table-layout: fixed !important;
        border-spacing: 8px 0 !important;
        margin-bottom: 14px !important;
        page-break-inside: avoid !important;
        break-inside: avoid !important;
      }
      .report-analytical-col {
        display: table-cell !important;
        vertical-align: top !important;
        overflow: visible !important;
        page-break-inside: auto !important;
        break-inside: auto !important;
      }
      .report-analytical-body {
        display: block !important;
        overflow: visible !important;
      }
      .report-analytical-kit-block {
        overflow: visible !important;
        margin-bottom: 8px !important;
        page-break-inside: auto; break-inside: auto;
      }
      .report-analytical-col-footer {
        display: table-cell !important;
        vertical-align: top !important;
        page-break-inside: avoid !important;
        break-inside: avoid !important;
      }
      .report-result-cards { page-break-inside: avoid; break-inside: avoid; }

      /* Force background colors */
      .report-td-best { background: #f0fdf4 !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .report-td-tie { background: #fffbeb !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .report-tfoot-row .report-td { background: #f1f5f9 !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .report-th-solution { background: #0f4c75 !important; color: #fff !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .report-th-result { background: #1e293b !important; color: #fff !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
      .report-result-card-best { background: #f0fdf4 !important; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    }
  `;
  document.head.appendChild(style);
}

// ─── Print Root Portal ────────────────────────────────────────────────────────

function ensurePrintRoot(): HTMLElement {
  let el = document.getElementById('cerberus-print-root');
  if (!el) {
    el = document.createElement('div');
    el.id = 'cerberus-print-root';
    el.style.display = 'none';
    document.body.appendChild(el);
  }
  return el;
}

// ─── Main Modal ───────────────────────────────────────────────────────────────

export function PrintReportModal({
  isOpen,
  onClose,
  analise: analiseFromProps,
  analiseId,
  config = DEFAULT_REPORT_CONFIG,
}: Props) {
  const { user, userCompanies, activeCompanyId } = useAuth();
  const [analise, setAnalise] = useState<Analysis | null>(analiseFromProps);
  const [company, setCompany] = useState<CompanyInfo | null>(null);
  const [loadingData, setLoadingData] = useState(false);
  const [printing, setPrinting] = useState(false);
  const [kitsMap, setKitsMap] = useState<Record<string, KitDetail>>({});
  const [loadingKits, setLoadingKits] = useState(false);
  const printContentRef = useRef<HTMLDivElement>(null);
  const generatedAt = useRef(fmtDate(new Date().toISOString()));
  const { imprimirAnalitico } = config;
  const [paperSize, setPaperSize] = useState<ReportPaperSize>(config.paperSize || 'A4');

  useEffect(() => {
    if (isOpen) {
      setPaperSize(config.paperSize || 'A4');
    }
  }, [isOpen, config.paperSize]);

  useEffect(() => {
    applyPrintPageSize(paperSize);
  }, [paperSize]);

  // Inject print styles once
  useEffect(() => {
    injectPrintStyles();
    ensurePrintRoot();
  }, []);

  // Fetch analysis if only id provided (from list)
  useEffect(() => {
    if (!isOpen) return;
    if (analiseFromProps) {
      setAnalise(analiseFromProps);
      return;
    }
    if (!analiseId) return;
    setLoadingData(true);
    api
      .get<Analysis>(`/solution-analysis/${analiseId}`)
      .then(({ data }) => setAnalise(data))
      .catch(() => setAnalise(null))
      .finally(() => setLoadingData(false));
  }, [isOpen, analiseId, analiseFromProps]);

  // Fetch company info + logo → base64
  const loadCompany = useCallback(async () => {
    const activeCompany = userCompanies.find((c) => c.company_id === activeCompanyId);
    if (!activeCompany) return;

    const nome = activeCompany.company_name;
    let logoBase64: string | null = null;

    try {
      const { data } = await api.get(`/companies/${activeCompany.company_id}`);
      if (data.logo_url) {
        const baseUrl = (import.meta.env.VITE_API_URL as string | undefined) ?? 'http://localhost:8000';
        const logoUrl = data.logo_url.startsWith('http') ? data.logo_url : `${baseUrl}${data.logo_url}`;
        logoBase64 = await toBase64(logoUrl);
      }
    } catch {
      // logo não disponível — usa placeholder
    }

    setCompany({ nome, logoBase64 });
  }, [activeCompanyId, userCompanies]);

  useEffect(() => {
    if (isOpen) {
      generatedAt.current = fmtDate(new Date().toISOString());
      loadCompany();
    } else {
      setKitsMap({});
    }
  }, [isOpen, loadCompany]);

  const isKitsAnalysis = Boolean(
    analise &&
      (['KITS', 'KITS_VENDA', 'KITS_LOCACAO', 'KITS_INSTALACAO'].includes(analise.tipo_analise) ||
        analise.items.some((i) => i.kit_a_id || i.kit_b_id || i.kit_c_id))
  );

  // Fetch kit compositions whenever this is a Kits analysis
  useEffect(() => {
    if (!isOpen || !analise || !isKitsAnalysis) return;
    const kitIds = Array.from(
      new Set(
        analise.items
          .flatMap((i) => [i.kit_a_id, i.kit_b_id, i.kit_c_id])
          .filter((id): id is string => Boolean(id))
      )
    ).filter((id) => !kitsMap[id]);

    if (kitIds.length === 0) return;

    let cancelled = false;
    setLoadingKits(true);
    Promise.all(
      kitIds.map((id) =>
        api
          .get<KitDetail>(`/opportunity-kits/${id}`)
          .then(({ data }) => [id, data] as const)
          .catch(() => null)
      )
    )
      .then((entries) => {
        if (cancelled) return;
        setKitsMap((prev) => {
          const next = { ...prev };
          for (const entry of entries) {
            if (entry) next[entry[0]] = entry[1];
          }
          return next;
        });
      })
      .finally(() => {
        if (!cancelled) setLoadingKits(false);
      });

    return () => {
      cancelled = true;
    };
  }, [isOpen, analise, isKitsAnalysis, kitsMap]);

  // ── Print handler ──────────────────────────────────────────────────────────

  const handlePrint = useCallback(() => {
    if (!printContentRef.current) return;
    applyPrintPageSize(paperSize);
    const printRoot = ensurePrintRoot();
    printRoot.style.display = 'block';
    printRoot.innerHTML = printContentRef.current.outerHTML;

    setPrinting(true);
    // Small delay to allow DOM paint before print dialog
    setTimeout(() => {
      window.print();
      printRoot.style.display = 'none';
      printRoot.innerHTML = '';
      setPrinting(false);
    }, 150);
  }, [paperSize]);

  if (!isOpen) return null;

  // Derived
  const isReady = !!analise && !!company;
  const active = analise ? activeSolutions(analise.items) : new Set<'A' | 'B' | 'C'>();
  const nomes: Record<string, string> = analise
    ? {
        A: analise.nome_solucao_a || 'Solução A',
        B: analise.nome_solucao_b || 'Solução B',
        C: analise.nome_solucao_c || 'Solução C',
      }
    : {};
  const userName = user?.name ?? 'Desconhecido';

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/60 backdrop-blur-sm px-2 pt-4 pb-6 overflow-y-auto">
      <div
        className="bg-surface rounded-2xl shadow-2xl w-full border border-border-subtle flex flex-col"
        style={{ maxWidth: paperSize === 'A3' ? '440mm' : '330mm' }}
      >
        {/* Modal toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 border-b border-border-subtle bg-bg-subtle rounded-t-2xl">
          <span className="text-sm font-bold text-text-primary flex items-center gap-2">
            <Printer className="w-4 h-4 text-slate-500" />
            Pré-visualização do Relatório
          </span>
          <div className="flex flex-wrap items-center gap-3">
            {isKitsAnalysis && loadingKits && (
              <span className="flex items-center gap-1.5 text-xs text-slate-500">
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                Carregando kits...
              </span>
            )}
            <div className="flex items-center gap-1 bg-white border border-slate-200 rounded-lg p-0.5 text-xs">
              <span className="px-2 text-slate-500 font-medium">Papel:</span>
              {(['A4', 'A3'] as const).map((sz) => (
                <button
                  key={sz}
                  type="button"
                  onClick={() => setPaperSize(sz)}
                  className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                    paperSize === sz
                      ? 'bg-slate-800 text-white'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {sz} Paisagem
                </button>
              ))}
            </div>
            <button
              onClick={handlePrint}
              disabled={!isReady || printing || (isKitsAnalysis && loadingKits)}
              className="flex items-center gap-2 px-4 py-1.5 bg-slate-800 text-white text-sm font-semibold rounded-lg hover:bg-slate-700 disabled:opacity-40 transition-colors"
            >
              {printing ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Printer className="w-4 h-4" />
              )}
              {printing ? 'Preparando...' : 'Imprimir / Salvar PDF'}
            </button>
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200 transition-colors"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Preview content */}
        <div className="overflow-auto p-4 bg-slate-100 rounded-b-2xl">
          {loadingData || !isReady ? (
            <div className="flex items-center justify-center py-24 gap-3 text-slate-500">
              <Loader2 className="w-6 h-6 animate-spin" />
              <span className="text-sm">Carregando dados do relatório...</span>
            </div>
          ) : (
            /* The landscape white paper (A4 or A3) */
            <div
              className="bg-white mx-auto shadow-md rounded"
              style={{
                maxWidth: paperSize === 'A3' ? '420mm' : '297mm',
                minHeight: paperSize === 'A3' ? '297mm' : '210mm',
              }}
            >
              {/* This div is what gets cloned to print root */}
              <div
                ref={printContentRef}
                className={`print-report-scroll ${paperSize === 'A3' ? 'report-paper-a3' : 'report-paper-a4'}`}
              >
                <ReportHeader
                  company={company!}
                  analise={analise!}
                  userName={userName}
                  generatedAt={generatedAt.current}
                />

                <AnalysisHeader analise={analise!} active={active} nomes={nomes} />

                {analise!.items.length > 0 ? (
                  <>
                    {isKitsAnalysis && imprimirAnalitico ? (
                      <AnalyticalKitsGrid
                        analise={analise!}
                        active={active}
                        nomes={nomes}
                        kitsMap={kitsMap}
                        config={config}
                      />
                    ) : (
                      <ComparativeGrid
                        analise={analise!}
                        active={active}
                        nomes={nomes}
                        isKitsAnalysis={isKitsAnalysis}
                        kitsMap={kitsMap}
                      />
                    )}
                    <FinalResult
                      analise={analise!}
                      active={active}
                      nomes={nomes}
                      onlyCost={Boolean(isKitsAnalysis && imprimirAnalitico && config.mostrarApenasCusto)}
                      isKitsAnalysis={isKitsAnalysis}
                      kitsMap={kitsMap}
                    />
                  </>
                ) : (
                  <div style={{ padding: '20px 0', color: '#94a3b8', fontStyle: 'italic' }}>
                    Nenhum item lançado na grid comparativa.
                  </div>
                )}

                <div className="report-footer">
                  <span>Cerberus — Sistema Comercial</span>
                  <span>Gerado em {generatedAt.current} por {userName}</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
