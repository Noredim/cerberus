import React, { useEffect, useState } from 'react';
import {
    Building2,
    MapPin,
    ChevronLeft,
    Save,
    Search,
    Loader2,
    XCircle
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from '../../services/api';
import { useCompanies } from '../companies/hooks/useCompanies';

interface State {
    id: string;
    sigla: string;
    nome: string;
}

interface Municipality {
    id: string;
    nome: string;
    state_id: string;
}

const SupplierForm: React.FC = () => {
    const { id } = useParams();
    const navigate = useNavigate();

    const [activeTab, setActiveTab] = useState('basic');
    const [loading, setLoading] = useState(false);
    const [lookupLoading, setLookupLoading] = useState(false);
    const [states, setStates] = useState<State[]>([]);
    const [cities, setCities] = useState<Municipality[]>([]);
    const [submitError, setSubmitError] = useState<string>('');

    const { lookupCNPJ } = useCompanies();

    const [formData, setFormData] = useState<any>({
        cnpj: '',
        razao_social: '',
        nome_fantasia: '',
        email: '',
        telefone: '',
        cep: '',
        logradouro: '',
        numero: '',
        complemento: '',
        bairro: '',
        municipality_id: '',
        state_id: '',
        active: true
    });

    const tabs = [
        { id: 'basic', label: 'Dados Básicos', icon: Building2 },
        { id: 'address', label: 'Endereço', icon: MapPin },
    ];

    useEffect(() => {
        const fetchInitialData = async () => {
            try {
                const statesRes = await api.get('/catalog/states');
                setStates(statesRes.data);

                if (id) {
                    setLoading(true);
                    const res = await api.get(`/cadastro/fornecedores/${id}`);
                    const supplier = res.data;
                    setFormData(supplier);
                    if (supplier.state_id) {
                        fetchCities(supplier.state_id);
                    }
                }
            } catch (err) {
                console.error(err);
            } finally {
                setLoading(false);
            }
        };
        fetchInitialData();
    }, [id]);

    const fetchCities = async (stateId: string) => {
        try {
            const res = await api.get(`/catalog/cities?state_id=${stateId}&page_size=1000`);
            setCities(res.data.items || res.data);
        } catch (err) {
            console.error(err);
        }
    };

    const handleCepLookup = async (cepValue?: string) => {
        const cep = (cepValue || formData.cep).replace(/\D/g, '');
        if (cep.length !== 8) return;

        try {
            const res = await api.get(`/utils/cep/${cep}`);
            const data = res.data;

            // Find state by signature
            const state = states.find(s => s.sigla === data.uf);

            if (state) {
                // Fetch cities for this state to find the ID
                const citiesRes = await api.get(`/catalog/cities?state_id=${state.id}`);
                const stateCities = citiesRes.data.items || citiesRes.data;
                setCities(stateCities);

                // Find city by IBGE code
                const city = stateCities.find((c: any) => String(c.ibge_id) === String(data.ibge));

                setFormData((prev: any) => ({
                    ...prev,
                    logradouro: prev.logradouro || data.logradouro,
                    bairro: prev.bairro || data.bairro,
                    state_id: state.id,
                    municipality_id: city?.id || prev.municipality_id
                }));
                return city?.id || '';
            }
        } catch (err) {
            console.error('Falha ao buscar CEP:', err);
        }
        return '';
    };

    const handleCnpjLookup = async () => {
        const cnpjStr = formData.cnpj?.replace(/\D/g, '') || '';
        if (cnpjStr.length < 14) return;
        setLookupLoading(true);
        try {
            const response = await lookupCNPJ(cnpjStr);

            if (!response.success) {
                alert('CNPJ não localizado.');
                return;
            }

            const result = response.normalizedData;

            // Map state acronym to ID
            const state = states.find(s => s.sigla === result.endereco?.uf);
            let cityId = '';

            if (state) {
                try {
                    const citiesRes = await api.get(`/catalog/cities?state_id=${state.id}`);
                    const stateCities = citiesRes.data.items || citiesRes.data;
                    setCities(stateCities);

                    // 1. Try mapping by CEP first (IBGE match)
                    if (result.endereco?.cep) {
                        const cepClean = result.endereco.cep.replace(/\D/g, '');
                        try {
                            const cepRes = await api.get(`/utils/cep/${cepClean}`);
                            const ibge = cepRes.data.ibge;
                            if (ibge) {
                                const cityByIbge = stateCities.find((c: any) => String(c.ibge_id) === String(ibge));
                                if (cityByIbge) cityId = cityByIbge.id;
                            }
                        } catch (e) {
                            console.error('Falha na validação do CEP no lookup de CNPJ');
                        }
                    }

                    // 2. Fallback by Name
                    if (!cityId && result.endereco?.municipio) {
                        const cityMatch = stateCities.find((c: any) =>
                            c.nome.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim() ===
                            result.endereco.municipio.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim()
                        );
                        if (cityMatch) cityId = cityMatch.id;
                    }
                } catch (e) {
                    console.error('Erro ao buscar cidades para o estado selecionado');
                }
            }

            const isSimples = Boolean(result.simples?.optante);
            const isSimei = Boolean(result.simei?.optante);

            setFormData((prev: any) => ({
                ...prev,
                razao_social: result.razaoSocial || prev.razao_social,
                nome_fantasia: result.nomeFantasia || prev.nome_fantasia,
                email: result.email || prev.email,
                telefone: result.telefone || prev.telefone,
                logradouro: result.endereco?.logradouro || prev.logradouro,
                numero: result.endereco?.numero || prev.numero,
                complemento: result.endereco?.complemento || prev.complemento,
                bairro: result.endereco?.bairro || prev.bairro,
                cep: result.endereco?.cep || prev.cep,
                state_id: state?.id || prev.state_id,
                municipality_id: cityId || prev.municipality_id,
                forma_apuracao_ibscbs: isSimei ? 'MEI' : isSimples ? 'SIMPLES_DAS' : 'REGULAR',
                crt: (isSimples || isSimei) ? '1' : '3',
                simples_optante: isSimples,
                simples_data_opcao: result.simples?.data_opcao || prev.simples_data_opcao,
                simei_optante: isSimei,
                situacao_cadastral: result.situacaoCadastral || prev.situacao_cadastral,
                data_situacao: result.dataSituacao || prev.data_situacao,
                motivo_situacao: result.motivoSituacao || prev.motivo_situacao,
                situacao_especial: result.situacaoEspecial || prev.situacao_especial,
                efr: result.efr || prev.efr,
                rfb_raw_json: result.rawJson || undefined,
            }));

        } catch (err: any) {
            console.error('Lookup error:', err);
            alert('Falha ao consultar CNPJ. Verifique a conexão ou tente novamente.');
        } finally {
            setLookupLoading(false);
        }
    };

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setSubmitError('');

        try {
            if (id) {
                await api.put(`/cadastro/fornecedores/${id}`, formData);
            } else {
                await api.post('/cadastro/fornecedores', formData);
            }
            navigate('/cadastros/fornecedores');
        } catch (err: any) {
            const msg = err.response?.data?.detail || 'Erro ao salvar fornecedor.';
            setSubmitError(typeof msg === 'string' ? msg : JSON.stringify(msg));
        }
    };

    if (loading) {
        return (
            <div className="flex items-center justify-center h-64">
                <Loader2 className="w-8 h-8 animate-spin text-brand-primary" />
            </div>
        );
    }

    return (
        <div className="space-y-6 w-full pb-10">
            <header className="flex items-center justify-between">
                <div className="flex items-center gap-4">
                    <button
                        onClick={() => navigate('/cadastros/fornecedores')}
                        className="p-2 rounded-md hover:bg-bg-deep text-text-muted transition-colors cursor-pointer"
                    >
                        <ChevronLeft className="w-6 h-6" />
                    </button>
                    <div>
                        <h1 className="text-3xl font-display font-bold text-text-primary tracking-tight">
                            {id ? 'Editar' : 'Novo'} <span className="text-brand-primary">Fornecedor</span>
                        </h1>
                        <p className="text-text-muted mt-1">Dados cadastrais simplificados.</p>
                    </div>
                </div>

                <button
                    form="supplier-form"
                    type="submit"
                    className="flex items-center gap-2 bg-brand-primary text-white px-6 py-2.5 rounded-md font-semibold hover:bg-brand-primary/90 transition-colors shadow-md cursor-pointer"
                >
                    <Save className="w-5 h-5" />
                    Salvar Fornecedor
                </button>
            </header>

            <div className="grid grid-cols-1 lg:grid-cols-4 gap-8">
                <div className="lg:col-span-1 space-y-2">
                    {tabs.map((tab) => (
                        <button
                            key={tab.id}
                            onClick={() => setActiveTab(tab.id)}
                            className={`w-full flex items-center gap-3 p-3.5 rounded-lg border transition-all cursor-pointer ${activeTab === tab.id
                                ? 'bg-brand-primary/5 border-brand-primary text-brand-primary font-bold shadow-sm'
                                : 'bg-surface border-border-subtle text-text-muted hover:border-brand-primary/30 hover:text-text-primary'
                                }`}
                        >
                            <tab.icon className={`w-5 h-5 ${activeTab === tab.id ? 'text-brand-primary' : ''}`} />
                            <span className="text-[15px] flex-1 text-left">{tab.label}</span>
                        </button>
                    ))}
                </div>

                <div className="lg:col-span-3 bg-surface rounded-lg border border-border-subtle shadow-sm p-8 min-h-[400px]">
                    <form id="supplier-form" onSubmit={handleSubmit} className="space-y-6">
                        {submitError && (
                            <div className="p-4 bg-red-50/10 border border-red-500/30 rounded-lg flex items-center gap-3 text-red-500 text-sm">
                                <XCircle className="w-5 h-5 shrink-0" />
                                {submitError}
                            </div>
                        )}

                        <AnimatePresence mode="wait">
                            {activeTab === 'basic' && (
                                <motion.div
                                    key="basic"
                                    initial={{ opacity: 0, x: 10 }}
                                    animate={{ opacity: 1, x: 0 }}
                                    exit={{ opacity: 0, x: -10 }}
                                    className="space-y-6"
                                >
                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">CNPJ</label>
                                            <div className="flex gap-2">
                                                <input
                                                    type="text"
                                                    maxLength={18}
                                                    value={formData.cnpj}
                                                    onChange={e => setFormData({ ...formData, cnpj: e.target.value })}
                                                    className="flex-1 bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                                    required
                                                />
                                                <button
                                                    type="button"
                                                    onClick={handleCnpjLookup}
                                                    disabled={lookupLoading || (formData.cnpj?.replace(/\D/g, '') || '').length < 14}
                                                    className="flex items-center gap-2 bg-brand-primary/10 text-brand-primary px-4 py-2 rounded-md hover:bg-brand-primary/20 transition-all text-sm font-semibold disabled:opacity-50 cursor-pointer border border-brand-primary/20"
                                                >
                                                    {lookupLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
                                                    Consultar
                                                </button>
                                            </div>
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Razão Social</label>
                                            <input
                                                type="text"
                                                value={formData.razao_social}
                                                onChange={e => setFormData({ ...formData, razao_social: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                                required
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Nome Fantasia</label>
                                            <input
                                                type="text"
                                                value={formData.nome_fantasia}
                                                onChange={e => setFormData({ ...formData, nome_fantasia: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">E-mail</label>
                                            <input
                                                type="email"
                                                value={formData.email}
                                                onChange={e => setFormData({ ...formData, email: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Telefone</label>
                                            <input
                                                type="text"
                                                value={formData.telefone}
                                                onChange={e => setFormData({ ...formData, telefone: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            />
                                        </div>
                                    </div>
                                </motion.div>
                            )}

                            {activeTab === 'address' && (
                                <motion.div
                                    key="address"
                                    initial={{ opacity: 0, x: 10 }}
                                    animate={{ opacity: 1, x: 0 }}
                                    exit={{ opacity: 0, x: -10 }}
                                    className="space-y-6"
                                >
                                    <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">CEP</label>
                                            <div className="flex gap-2">
                                                <input
                                                    type="text"
                                                    value={formData.cep}
                                                    onChange={e => setFormData({ ...formData, cep: e.target.value.replace(/\D/g, '') })}
                                                    className="flex-1 bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                                />
                                                <button
                                                    type="button"
                                                    onClick={() => handleCepLookup()}
                                                    className="p-2 bg-brand-primary/10 text-brand-primary rounded-md hover:bg-brand-primary/20 transition-all cursor-pointer border border-brand-primary/20"
                                                >
                                                    <Search className="w-4 h-4" />
                                                </button>
                                            </div>
                                        </div>

                                        <div className="md:col-span-2 space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Logradouro</label>
                                            <input
                                                type="text"
                                                value={formData.logradouro}
                                                onChange={e => setFormData({ ...formData, logradouro: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Número</label>
                                            <input
                                                type="text"
                                                value={formData.numero}
                                                onChange={e => setFormData({ ...formData, numero: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Complemento</label>
                                            <input
                                                type="text"
                                                value={formData.complemento}
                                                onChange={e => setFormData({ ...formData, complemento: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Bairro</label>
                                            <input
                                                type="text"
                                                value={formData.bairro}
                                                onChange={e => setFormData({ ...formData, bairro: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Estado (UF)</label>
                                            <select
                                                value={formData.state_id}
                                                onChange={e => {
                                                    setFormData({ ...formData, state_id: e.target.value, municipality_id: '' });
                                                    fetchCities(e.target.value);
                                                }}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            >
                                                <option value="">Selecione...</option>
                                                {states.map(s => (
                                                    <option key={s.id} value={s.id}>{s.sigla} - {s.nome}</option>
                                                ))}
                                            </select>
                                        </div>

                                        <div className="md:col-span-2 space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Município</label>
                                            <select
                                                value={formData.municipality_id}
                                                onChange={e => setFormData({ ...formData, municipality_id: e.target.value })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                            >
                                                <option value="">Selecione o estado primeiro...</option>
                                                {cities.map(c => (
                                                    <option key={c.id} value={c.id}>{c.nome}</option>
                                                ))}
                                            </select>
                                        </div>

                                        <div className="md:col-span-2 pt-4 mt-2 border-t border-border-subtle space-y-4">
                                            <div>
                                                <h3 className="text-sm font-bold text-text-primary">Perfil Fiscal IBS / CBS (LC 214/2025)</h3>
                                                <p className="text-xs text-text-muted">Apuração do fornecedor para previsão e conferência de crédito na compra.</p>
                                            </div>
                                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                                                <div className="space-y-1.5">
                                                    <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Apuração IBS/CBS</label>
                                                    <select
                                                        value={(formData as any).forma_apuracao_ibscbs || 'PENDENTE_COMPROVACAO'}
                                                        onChange={e => setFormData({ ...formData, forma_apuracao_ibscbs: e.target.value } as any)}
                                                        className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-3 outline-none focus:border-brand-primary text-sm"
                                                    >
                                                        <option value="PENDENTE_COMPROVACAO">Pendente de Comprovação</option>
                                                        <option value="REGULAR">Regime Regular</option>
                                                        <option value="SIMPLES_DAS">Simples Nacional no DAS</option>
                                                        <option value="SIMPLES_OPCAO_REGULAR">Simples c/ Opção Regular</option>
                                                        <option value="MEI">MEI</option>
                                                        <option value="NAO_CONTRIBUINTE">Não Contribuinte</option>
                                                        <option value="EXTERIOR_ESPECIFICO">Exterior / Regime Específico</option>
                                                    </select>
                                                </div>
                                                <div className="space-y-1.5">
                                                    <label className="text-xs font-bold text-text-muted uppercase tracking-wider">CRT / Semestre Opção</label>
                                                    <input
                                                        type="text"
                                                        value={(formData as any).semestre_opcao_regular || ''}
                                                        onChange={e => setFormData({ ...formData, semestre_opcao_regular: e.target.value } as any)}
                                                        placeholder="Ex.: 2027-S1"
                                                        className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-3 outline-none focus:border-brand-primary text-sm font-mono"
                                                    />
                                                </div>
                                                <div className="space-y-1.5">
                                                    <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Município IBGE</label>
                                                    <input
                                                        type="text"
                                                        value={(formData as any).municipio_ibge || ''}
                                                        onChange={e => setFormData({ ...formData, municipio_ibge: e.target.value } as any)}
                                                        placeholder="7 dígitos IBGE"
                                                        className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-3 outline-none focus:border-brand-primary text-sm font-mono"
                                                    />
                                                </div>
                                            </div>
                                            {((formData as any).situacao_cadastral || (formData as any).simples_optante !== undefined || (formData as any).efr) && (
                                                <div className="rounded-lg border border-border-subtle bg-bg-deep p-3 text-xs space-y-2">
                                                    <div className="flex flex-wrap items-center gap-2">
                                                        <span className="font-bold text-text-muted uppercase">Dados Receita Federal (RFB):</span>
                                                        {(formData as any).situacao_cadastral && (
                                                            <span className={`px-2 py-0.5 rounded font-semibold ${String((formData as any).situacao_cadastral).toUpperCase() === 'ATIVA' ? 'bg-emerald-500/15 text-emerald-600' : 'bg-red-500/15 text-red-600'}`}>
                                                                Situação: {(formData as any).situacao_cadastral}
                                                            </span>
                                                        )}
                                                        {(formData as any).simples_optante && (
                                                            <span className="px-2 py-0.5 rounded bg-sky-500/15 text-sky-600 font-semibold">
                                                                Simples Nacional {(formData as any).simples_data_opcao ? `(desde ${(formData as any).simples_data_opcao})` : ''}
                                                            </span>
                                                        )}
                                                        {(formData as any).simei_optante && (
                                                            <span className="px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-600 font-semibold">
                                                                Optante SIMEI / MEI
                                                            </span>
                                                        )}
                                                        {(formData as any).efr && (
                                                            <span className="px-2 py-0.5 rounded bg-amber-500/15 text-amber-600 font-semibold">
                                                                EFR: {(formData as any).efr}
                                                            </span>
                                                        )}
                                                    </div>
                                                    {((formData as any).situacao_cadastral && String((formData as any).situacao_cadastral).toUpperCase() !== 'ATIVA') || (formData as any).situacao_especial ? (
                                                        <p className="text-red-600 font-medium">
                                                            Alerta cadastral RFB: {(formData as any).motivo_situacao || (formData as any).situacao_especial || 'Situação cadastral irregular — verificar elegibilidade de crédito IBS/CBS.'}
                                                        </p>
                                                    ) : null}
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                </motion.div>
                            )}
                        </AnimatePresence>
                    </form>
                </div>
            </div>
        </div>
    );
};

export default SupplierForm;
