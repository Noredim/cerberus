import React, { useEffect, useState } from 'react';
import {
    Users,
    MapPin,
    ChevronLeft,
    Save,
    Search,
    Loader2,
    XCircle,
    CheckCircle2,
    AlertCircle
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from '../../services/api';
import { useCompanies } from '../companies/hooks/useCompanies';
import { customerApi } from './api/customerApi';
import { isValidCpf, isValidCnpj } from '../../components/modals/QuickCustomerCreateModal';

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

const CustomerForm: React.FC = () => {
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
        codigo_cliente_service: null,
        razao_social: '',
        nome_fantasia: '',
        email: '',
        telefone: '',
        tipo: 'PRIVADO',
        esfera: '',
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
        { id: 'basic', label: 'Dados Básicos', icon: Users },
        { id: 'address', label: 'Endereço', icon: MapPin },
    ];

    useEffect(() => {
        const fetchInitialData = async () => {
            try {
                const statesRes = await api.get('/catalog/states');
                setStates(statesRes.data);

                if (id) {
                    setLoading(true);
                    const customer = await customerApi.get(id);
                    setFormData(customer);
                    if (customer.state_id) {
                        fetchCities(customer.state_id);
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

            const state = states.find(s => s.sigla === data.uf);

            if (state) {
                const citiesRes = await api.get(`/catalog/cities?state_id=${state.id}`);
                const stateCities = citiesRes.data.items || citiesRes.data;
                setCities(stateCities);

                const city = stateCities.find((c: any) => String(c.ibge_id) === String(data.ibge));

                setFormData((prev: any) => ({
                    ...prev,
                    logradouro: prev.logradouro || data.logradouro,
                    bairro: prev.bairro || data.bairro,
                    state_id: state.id,
                    municipality_id: city?.id || prev.municipality_id
                }));
            }
        } catch (err) {
            console.error('Falha ao buscar CEP:', err);
        }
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
            const state = states.find(s => s.sigla === result.endereco?.uf);
            let cityId = '';

            if (state) {
                try {
                    const citiesRes = await api.get(`/catalog/cities?state_id=${state.id}`);
                    const stateCities = citiesRes.data.items || citiesRes.data;
                    setCities(stateCities);

                    if (result.endereco?.cep) {
                        const cepClean = result.endereco.cep.replace(/\D/g, '');
                        try {
                            const cepRes = await api.get(`/utils/cep/${cepClean}`);
                            const ibge = cepRes.data.ibge;
                            if (ibge) {
                                const cityByIbge = stateCities.find((c: any) => String(c.ibge_id) === String(ibge));
                                if (cityByIbge) cityId = cityByIbge.id;
                            }
                        } catch (e) { }
                    }

                    if (!cityId && result.endereco?.municipio) {
                        const cityMatch = stateCities.find((c: any) =>
                            c.nome.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim() ===
                            result.endereco.municipio.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toUpperCase().trim()
                        );
                        if (cityMatch) cityId = cityMatch.id;
                    }
                } catch (e) { }
            }

            const efrVal = (result.efr || '').trim();
            const efrUpper = efrVal.toUpperCase();
            const inferredEsfera = efrUpper.includes('UNIAO') || efrUpper.includes('UNIÃO') || efrUpper.includes('FEDERAL')
                ? 'UNIAO'
                : efrUpper.includes('ESTADO') || efrUpper.includes('ESTADUAL')
                ? 'ESTADUAL'
                : efrUpper.includes('DF') || efrUpper.includes('DISTRITO')
                ? 'DF'
                : efrUpper.includes('MUNICIP') || efrUpper.includes('PREFEIT')
                ? 'MUNICIPAL'
                : undefined;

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
                tipo: efrVal ? 'PUBLICO' : prev.tipo,
                esfera_ente_publico: efrVal ? (prev.esfera_ente_publico || inferredEsfera || '') : prev.esfera_ente_publico,
                elegivel_art_144_ii: efrVal ? true : prev.elegivel_art_144_ii,
                simples_optante: Boolean(result.simples?.optante),
                simples_data_opcao: result.simples?.data_opcao || prev.simples_data_opcao,
                simei_optante: Boolean(result.simei?.optante),
                situacao_cadastral: result.situacaoCadastral || prev.situacao_cadastral,
                data_situacao: result.dataSituacao || prev.data_situacao,
                motivo_situacao: result.motivoSituacao || prev.motivo_situacao,
                situacao_especial: result.situacaoEspecial || prev.situacao_especial,
                efr: efrVal || prev.efr,
                rfb_raw_json: result.rawJson || undefined,
            }));

        } catch (err: any) {
            console.error('Lookup error:', err);
            alert('Falha ao consultar CNPJ.');
        } finally {
            setLookupLoading(false);
        }
    };

    const handleDocumentChange = (val: string) => {
        const raw = val.replace(/\D/g, '').slice(0, 14);
        let formatted = raw;
        if (raw.length <= 11) {
            // CPF: 000.000.000-00
            formatted = raw
                .replace(/(\d{3})(\d)/, '$1.$2')
                .replace(/(\d{3})(\d)/, '$1.$2')
                .replace(/(\d{3})(\d{1,2})$/, '$1-$2');
        } else {
            // CNPJ: 00.000.000/0000-00
            formatted = raw
                .replace(/(\d{2})(\d)/, '$1.$2')
                .replace(/(\d{3})(\d)/, '$1.$2')
                .replace(/(\d{3})(\d)/, '$1/$2')
                .replace(/(\d{4})(\d{1,2})$/, '$1-$2');
        }
        setFormData((prev: any) => ({ ...prev, cnpj: formatted }));
    };

    const cleanDoc = formData.cnpj ? String(formData.cnpj).replace(/\D/g, '') : '';
    const isCpf = cleanDoc.length <= 11;
    const isCompleteDoc = cleanDoc.length === 11 || cleanDoc.length === 14;
    const isDocValid = isCompleteDoc ? (isCpf ? isValidCpf(cleanDoc) : isValidCnpj(cleanDoc)) : false;

    const handleSubmit = async (e: React.FormEvent) => {
        e.preventDefault();
        setSubmitError('');

        if (!cleanDoc || !formData.razao_social) {
            setSubmitError('Preencha o CPF/CNPJ e o Nome / Razão Social.');
            return;
        }

        if (cleanDoc.length === 11) {
            if (!isValidCpf(cleanDoc)) {
                setSubmitError('CPF inválido. Verifique o número digitado.');
                return;
            }
        } else if (cleanDoc.length === 14) {
            if (!isValidCnpj(cleanDoc)) {
                setSubmitError('CNPJ inválido. Verifique o número digitado.');
                return;
            }
        } else {
            setSubmitError('O documento deve ser um CPF (11 dígitos) ou CNPJ (14 dígitos).');
            return;
        }

        try {
            const payload = {
                ...formData,
                cnpj: cleanDoc,
                tipo_pessoa: cleanDoc.length > 11 ? 'J' : 'F'
            };

            if (id) {
                await customerApi.update(id, payload);
            } else {
                await customerApi.create(payload);
            }
            navigate('/cadastros/clientes');
        } catch (err: any) {
            const msg = err.response?.data?.erro || err.response?.data?.detail || 'Erro ao salvar cliente.';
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
                        onClick={() => navigate('/cadastros/clientes')}
                        className="p-2 rounded-md hover:bg-bg-deep text-text-muted transition-colors cursor-pointer"
                    >
                        <ChevronLeft className="w-6 h-6" />
                    </button>
                    <div>
                        <h1 className="text-3xl font-display font-bold text-text-primary tracking-tight">
                            {id ? 'Editar' : 'Novo'} <span className="text-brand-primary">Cliente</span>
                        </h1>
                        <p className="text-text-muted mt-1">Dados cadastrais de clientes.</p>
                    </div>
                </div>

                <button
                    form="customer-form"
                    type="submit"
                    className="flex items-center gap-2 bg-brand-primary text-white px-6 py-2.5 rounded-md font-semibold hover:bg-brand-primary/90 transition-colors shadow-md cursor-pointer"
                >
                    <Save className="w-5 h-5" />
                    Salvar Cliente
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
                    <form id="customer-form" onSubmit={handleSubmit} className="space-y-6">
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
                                            <div className="flex items-center justify-between">
                                                <label className="text-xs font-bold text-text-muted uppercase tracking-wider">
                                                    {isCpf ? 'CPF (Pessoa Física) *' : 'CNPJ (Pessoa Jurídica) *'}
                                                </label>
                                                {isCompleteDoc && (
                                                    <span className={`text-[10px] font-bold flex items-center gap-1 ${isDocValid ? 'text-emerald-500' : 'text-red-500'}`}>
                                                        {isDocValid ? <CheckCircle2 className="w-3.5 h-3.5" /> : <AlertCircle className="w-3.5 h-3.5" />}
                                                        {isDocValid ? (isCpf ? 'CPF Válido' : 'CNPJ Válido') : (isCpf ? 'CPF Inválido' : 'CNPJ Inválido')}
                                                    </span>
                                                )}
                                            </div>
                                            <div className="flex gap-2">
                                                <input
                                                    type="text"
                                                    maxLength={18}
                                                    value={formData.cnpj}
                                                    onChange={e => handleDocumentChange(e.target.value)}
                                                    placeholder="000.000.000-00 ou 00.000.000/0000-00"
                                                    className={`flex-1 bg-bg-deep border rounded-md py-2 px-4 outline-none transition-colors text-sm ${
                                                        isCompleteDoc ? (isDocValid ? 'border-emerald-500/50 focus:border-emerald-500' : 'border-red-500/50 focus:border-red-500') : 'border-border-subtle focus:border-brand-primary'
                                                    }`}
                                                    required
                                                />
                                                {!isCpf && (
                                                    <button
                                                        type="button"
                                                        onClick={handleCnpjLookup}
                                                        disabled={lookupLoading || cleanDoc.length < 14}
                                                        className="flex items-center gap-2 bg-brand-primary/10 text-brand-primary px-4 py-2 rounded-md hover:bg-brand-primary/20 transition-all text-sm font-semibold disabled:opacity-50 cursor-pointer border border-brand-primary/20"
                                                    >
                                                        {lookupLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
                                                        Consultar
                                                    </button>
                                                )}
                                            </div>
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">
                                                {isCpf ? 'Nome Completo *' : 'Razão Social *'}
                                            </label>
                                            <input
                                                type="text"
                                                value={formData.razao_social}
                                                onChange={e => setFormData({ ...formData, razao_social: e.target.value })}
                                                placeholder={isCpf ? 'Ex: João da Silva' : 'Ex: Razão Social Ltda'}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                                required
                                            />
                                        </div>

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Tipo de Cliente</label>
                                            <select
                                                value={formData.tipo}
                                                onChange={e => setFormData({ ...formData, tipo: e.target.value, esfera: e.target.value === 'PRIVADO' ? '' : formData.esfera })}
                                                className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                                required
                                            >
                                                <option value="PRIVADO">Privado</option>
                                                <option value="PUBLICO">Público</option>
                                            </select>
                                        </div>

                                        <AnimatePresence>
                                            {formData.tipo === 'PUBLICO' && (
                                                <motion.div
                                                    initial={{ opacity: 0, height: 0 }}
                                                    animate={{ opacity: 1, height: 'auto' }}
                                                    exit={{ opacity: 0, height: 0 }}
                                                    className="space-y-1.5 overflow-hidden"
                                                >
                                                    <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Esfera</label>
                                                    <select
                                                        value={formData.esfera}
                                                        onChange={e => setFormData({ ...formData, esfera: e.target.value })}
                                                        className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-4 outline-none focus:border-brand-primary transition-colors text-sm"
                                                        required
                                                    >
                                                        <option value="">Selecione...</option>
                                                        <option value="MUNICIPAL">Municipal</option>
                                                        <option value="ESTADUAL">Estadual</option>
                                                        <option value="FEDERAL">Federal</option>
                                                        <option value="AUTARQUIA">Autarquia</option>
                                                    </select>
                                                </motion.div>
                                            )}
                                        </AnimatePresence>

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

                                        <div className="space-y-1.5">
                                            <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Cód. Cliente Inside ERP</label>
                                            <input
                                                type="number"
                                                value={formData.codigo_cliente_service !== undefined && formData.codigo_cliente_service !== null ? formData.codigo_cliente_service : ''}
                                                onChange={e => setFormData({ ...formData, codigo_cliente_service: e.target.value ? parseInt(e.target.value, 10) : null })}
                                                placeholder="Ex: 8520"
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
                                                <p className="text-xs text-text-muted">Dados cadastrais para destinação, compras governamentais (arts. 472/473) e alíquota zero (art. 144, II).</p>
                                            </div>
                                            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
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
                                                <div className="space-y-1.5">
                                                    <label className="text-xs font-bold text-text-muted uppercase tracking-wider">Esfera Ente Público</label>
                                                    <select
                                                        value={(formData as any).esfera_ente_publico || ''}
                                                        onChange={e => setFormData({ ...formData, esfera_ente_publico: e.target.value } as any)}
                                                        className="w-full bg-bg-deep border border-border-subtle rounded-md py-2 px-3 outline-none focus:border-brand-primary text-sm"
                                                    >
                                                        <option value="">Não aplicável (Privado)</option>
                                                        <option value="MUNICIPAL">Município</option>
                                                        <option value="ESTADUAL">Estado</option>
                                                        <option value="DF">Distrito Federal</option>
                                                        <option value="UNIAO">União</option>
                                                        <option value="CONSORCIO_PUBLICO">Consórcio Público</option>
                                                        <option value="EMPRESA_PUBLICA_SEM">Empresa Pública / Soc. Ec. Mista</option>
                                                    </select>
                                                </div>
                                                <div className="space-y-1.5 flex items-end pb-1">
                                                    <label className="flex items-center gap-2 text-xs font-semibold text-text-primary cursor-pointer">
                                                        <input
                                                            type="checkbox"
                                                            checked={Boolean((formData as any).elegivel_art_144_ii)}
                                                            onChange={e => setFormData({ ...formData, elegivel_art_144_ii: e.target.checked } as any)}
                                                            className="w-4 h-4 rounded border-border-subtle text-brand-primary"
                                                        />
                                                        Elegível Art. 144, II (CEBAS / SUS)
                                                    </label>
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
                                                                EFR (Órgão Público): {(formData as any).efr}
                                                            </span>
                                                        )}
                                                    </div>
                                                    {((formData as any).situacao_cadastral && String((formData as any).situacao_cadastral).toUpperCase() !== 'ATIVA') || (formData as any).situacao_especial ? (
                                                        <p className="text-red-600 font-medium">
                                                            Alerta cadastral RFB: {(formData as any).motivo_situacao || (formData as any).situacao_especial || 'Situação cadastral irregular na Receita Federal.'}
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

export default CustomerForm;
