import { useEffect, useMemo, useState } from 'react';
import { api } from '../../services/api';
import { Button } from '../../components/ui/Button';
import Modal from '../../components/modals/Modal';
import { Plus, Search, Pencil, Trash2, Wrench, Lock } from 'lucide-react';

interface HstService {
  id: string;
  categoria: string;
  nome: string;
  unidade: string;
  minutos_un: number;
  hst_un: number;
  equipe?: string | null;
  origem_quantidade?: string | null;
  custo_proprio: number;
  compra_alvo: number;
  teto_compra: number;
  valor_venda: number;
  ativo: boolean;
  observacao?: string | null;
}

const fmtBRL = (v: number | string | null | undefined) =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(Number(v || 0));

const emptyForm = {
  categoria: 'CFTV',
  nome: '',
  unidade: 'un.',
  minutos_un: '60',
  hst_un: '1.000',
  equipe: 'Tabela HST',
  origem_quantidade: 'Digitada no projeto',
  custo_proprio: '0',
  compra_alvo: '0',
  teto_compra: '0',
  valor_venda: '0',
  ativo: true,
};

export function HstServicesList() {
  const [services, setServices] = useState<HstService[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [selectedCategory, setSelectedCategory] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<HstService | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const loadData = async () => {
    setLoading(true);
    try {
      const { data } = await api.get<HstService[]>('/hst-services');
      setServices(data || []);
    } catch (err) {
      console.error('Erro ao carregar Serviços HST:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const categories = useMemo(
    () => Array.from(new Set(services.map((s) => s.categoria))).sort(),
    [services]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return services.filter((s) => {
      if (selectedCategory && s.categoria !== selectedCategory) return false;
      if (!q) return true;
      return (
        s.nome.toLowerCase().includes(q) ||
        s.categoria.toLowerCase().includes(q) ||
        (s.equipe || '').toLowerCase().includes(q)
      );
    });
  }, [services, search, selectedCategory]);

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm);
    setError('');
    setModalOpen(true);
  };

  const openEdit = (svc: HstService) => {
    setEditing(svc);
    setForm({
      categoria: svc.categoria,
      nome: svc.nome,
      unidade: svc.unidade,
      minutos_un: String(svc.minutos_un),
      hst_un: String(svc.hst_un),
      equipe: svc.equipe || '',
      origem_quantidade: svc.origem_quantidade || '',
      custo_proprio: String(svc.custo_proprio),
      compra_alvo: String(svc.compra_alvo),
      teto_compra: String(svc.teto_compra),
      valor_venda: String(svc.valor_venda),
      ativo: svc.ativo,
    });
    setError('');
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.nome.trim() || !form.categoria.trim()) {
      setError('Informe categoria e nome do serviço.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const payload = {
        ...form,
        minutos_un: Number(form.minutos_un || 0),
        hst_un: Number(form.hst_un || 0),
        custo_proprio: Number(form.custo_proprio || 0),
        compra_alvo: Number(form.compra_alvo || 0),
        teto_compra: Number(form.teto_compra || 0),
        valor_venda: Number(form.valor_venda || 0),
      };
      if (editing) {
        await api.put(`/hst-services/${editing.id}`, payload);
      } else {
        await api.post('/hst-services', payload);
      }
      setModalOpen(false);
      await loadData();
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Erro ao salvar serviço HST.');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (svc: HstService) => {
    if (!window.confirm(`Excluir o serviço HST "${svc.nome}"?`)) return;
    try {
      await api.delete(`/hst-services/${svc.id}`);
      await loadData();
    } catch (err: any) {
      alert(err.response?.data?.detail || 'Erro ao excluir serviço HST.');
    }
  };

  return (
    <div className="p-6 space-y-6 max-w-full">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-text-primary flex items-center gap-2">
            <Wrench className="w-6 h-6 text-brand-primary" />
            Serviços HST (Grade de Mão de Obra)
          </h1>
          <p className="text-sm text-text-muted mt-0.5 flex items-center gap-1.5">
            <Lock className="w-3.5 h-3.5 text-amber-500" />
            Valores de venda padrão fixos nos Kits de Oportunidades (independente do MKP).
          </p>
        </div>
        <Button onClick={openCreate} className="gap-2">
          <Plus className="w-4 h-4" />
          Novo Serviço HST
        </Button>
      </div>

      <div className="flex flex-wrap items-center gap-3 bg-bg-surface border border-border-subtle rounded-xl p-4">
        <div className="relative flex-1 min-w-[240px]">
          <Search className="w-4 h-4 text-text-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Buscar serviço, categoria ou equipe..."
            className="w-full pl-9 pr-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-text-primary text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30"
          />
        </div>
        <select
          value={selectedCategory}
          onChange={(e) => setSelectedCategory(e.target.value)}
          className="px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-text-primary text-sm focus:outline-none focus:ring-2 focus:ring-brand-primary/30"
        >
          <option value="">Todas as categorias ({services.length})</option>
          {categories.map((cat) => (
            <option key={cat} value={cat}>
              {cat} ({services.filter((s) => s.categoria === cat).length})
            </option>
          ))}
        </select>
      </div>

      <div className="bg-bg-surface border border-border-subtle rounded-xl overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-text-muted text-sm">Carregando Serviços HST...</div>
        ) : filtered.length === 0 ? (
          <div className="p-8 text-center text-text-muted text-sm">Nenhum serviço HST encontrado.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-bg-deep border-b border-border-subtle text-xs uppercase text-text-muted">
                <tr>
                  <th className="py-3 px-4 text-left">Categoria</th>
                  <th className="py-3 px-4 text-left">Serviço</th>
                  <th className="py-3 px-3 text-center">Un.</th>
                  <th className="py-3 px-3 text-right">Min/un.</th>
                  <th className="py-3 px-3 text-right">HST/un.</th>
                  <th className="py-3 px-3 text-left">Equipe</th>
                  <th className="py-3 px-3 text-right">Custo Próprio</th>
                  <th className="py-3 px-3 text-right">Compra-Alvo</th>
                  <th className="py-3 px-3 text-right">Teto Compra</th>
                  <th className="py-3 px-3 text-right">Venda Padrão</th>
                  <th className="py-3 px-3 text-center">Ações</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border-subtle">
                {filtered.map((s) => (
                  <tr key={s.id} className="hover:bg-bg-deep/40 transition-colors">
                    <td className="py-2.5 px-4">
                      <span className="px-2 py-0.5 rounded bg-bg-deep border border-border-subtle text-xs font-semibold text-text-secondary">
                        {s.categoria}
                      </span>
                    </td>
                    <td className="py-2.5 px-4 font-medium text-text-primary">{s.nome}</td>
                    <td className="py-2.5 px-3 text-center text-text-muted">{s.unidade}</td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                      {Number(s.minutos_un).toFixed(1)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                      {Number(s.hst_un).toFixed(3)}
                    </td>
                    <td className="py-2.5 px-3 text-text-muted text-xs">{s.equipe || '—'}</td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-text-secondary">
                      {fmtBRL(s.custo_proprio)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-text-muted">
                      {fmtBRL(s.compra_alvo)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums text-text-muted">
                      {fmtBRL(s.teto_compra)}
                    </td>
                    <td className="py-2.5 px-3 text-right tabular-nums font-bold text-emerald-600 dark:text-emerald-400">
                      {fmtBRL(s.valor_venda)}
                    </td>
                    <td className="py-2.5 px-3 text-center">
                      <div className="flex items-center justify-center gap-1">
                        <button
                          onClick={() => openEdit(s)}
                          className="p-1.5 rounded hover:bg-brand-primary/10 text-text-muted hover:text-brand-primary transition-colors"
                          title="Editar"
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                        <button
                          onClick={() => handleDelete(s)}
                          className="p-1.5 rounded hover:bg-rose-100 text-text-muted hover:text-rose-600 transition-colors"
                          title="Excluir"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Modal
        isOpen={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editing ? 'Editar Serviço HST' : 'Novo Serviço HST'}
        maxWidth="lg"
      >
        <form onSubmit={handleSave} className="space-y-4">
          {error && (
            <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-xs">
              {error}
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Categoria *</label>
              <input
                type="text"
                value={form.categoria}
                onChange={(e) => setForm((p) => ({ ...p, categoria: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Unidade</label>
              <input
                type="text"
                value={form.unidade}
                onChange={(e) => setForm((p) => ({ ...p, unidade: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-xs font-semibold text-text-secondary mb-1">Nome do Serviço *</label>
              <input
                type="text"
                value={form.nome}
                onChange={(e) => setForm((p) => ({ ...p, nome: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
                required
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Min / un.</label>
              <input
                type="number"
                step="0.1"
                value={form.minutos_un}
                onChange={(e) => setForm((p) => ({ ...p, minutos_un: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">HST / un.</label>
              <input
                type="number"
                step="0.001"
                value={form.hst_un}
                onChange={(e) => setForm((p) => ({ ...p, hst_un: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Equipe</label>
              <input
                type="text"
                value={form.equipe}
                onChange={(e) => setForm((p) => ({ ...p, equipe: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Custo Próprio (R$)</label>
              <input
                type="number"
                step="0.01"
                value={form.custo_proprio}
                onChange={(e) => setForm((p) => ({ ...p, custo_proprio: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Compra-Alvo (R$)</label>
              <input
                type="number"
                step="0.01"
                value={form.compra_alvo}
                onChange={(e) => setForm((p) => ({ ...p, compra_alvo: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Teto de Compra (R$)</label>
              <input
                type="number"
                step="0.01"
                value={form.teto_compra}
                onChange={(e) => setForm((p) => ({ ...p, teto_compra: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-text-secondary mb-1">Valor de Venda Padrão (R$) *</label>
              <input
                type="number"
                step="0.01"
                value={form.valor_venda}
                onChange={(e) => setForm((p) => ({ ...p, valor_venda: e.target.value }))}
                className="w-full px-3 py-2 border border-border-subtle rounded-lg bg-bg-deep text-sm text-text-primary font-bold"
                required
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-3 border-t border-border-subtle">
            <Button type="button" variant="outline" onClick={() => setModalOpen(false)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? 'Salvando...' : 'Salvar'}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

export default HstServicesList;
