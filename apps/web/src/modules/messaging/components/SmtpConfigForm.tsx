import React, { useState, useEffect } from 'react';
import {
    Save,
    Send,
    Loader2,
    CheckCircle,
    XCircle,
    Eye,
    EyeOff,
    Plus,
    Trash2,
    Star,
    Mail,
    Edit2,
} from 'lucide-react';
import {
    type SmtpConfigAccount,
    getSmtpConfigs,
    createSmtpConfigAccount,
    updateSmtpConfigAccount,
    setDefaultSmtpConfigAccount,
    deleteSmtpConfigAccount,
    testSmtpConfig,
} from '../../../services/messagingService';

interface SmtpConfigFormProps {
    onSaved?: () => void;
}

const emptyForm = {
    account_label: '',
    is_default: false,
    is_active: true,
    smtp_host: '',
    smtp_port: 587,
    smtp_user: '',
    smtp_password: '',
    smtp_use_tls: true,
    smtp_use_ssl: false,
    sender_name: '',
    sender_email: '',
    imap_host: '',
    imap_port: 993,
    imap_user: '',
    imap_password: '',
    imap_use_ssl: true,
    imap_use_tls: false,
};

const SmtpConfigForm: React.FC<SmtpConfigFormProps> = ({ onSaved }) => {
    const [loading, setLoading] = useState(true);
    const [saving, setSaving] = useState(false);
    const [testing, setTesting] = useState(false);
    const [accounts, setAccounts] = useState<SmtpConfigAccount[]>([]);
    const [selectedAccountId, setSelectedAccountId] = useState<string | null>(null);
    const [isCreatingNew, setIsCreatingNew] = useState(false);

    const [testResult, setTestResult] = useState<{ success: boolean; message: string } | null>(null);
    const [showPassword, setShowPassword] = useState(false);
    const [showImapPassword, setShowImapPassword] = useState(false);
    const [form, setForm] = useState({ ...emptyForm });
    const [testEmail, setTestEmail] = useState('');

    useEffect(() => {
        loadConfigs();
    }, []);

    const populateFormFromAccount = (acc: SmtpConfigAccount) => {
        setSelectedAccountId(acc.id);
        setIsCreatingNew(false);
        setShowPassword(false);
        setShowImapPassword(false);
        setForm({
            account_label: acc.account_label || acc.sender_name || '',
            is_default: acc.is_default ?? false,
            is_active: acc.is_active ?? true,
            smtp_host: acc.smtp_host || '',
            smtp_port: acc.smtp_port || 587,
            smtp_user: acc.smtp_user || '',
            smtp_password: '',
            smtp_use_tls: acc.smtp_use_tls ?? true,
            smtp_use_ssl: acc.smtp_use_ssl ?? false,
            sender_name: acc.sender_name || '',
            sender_email: acc.sender_email || '',
            imap_host: acc.imap_host || '',
            imap_port: acc.imap_port || 993,
            imap_user: acc.imap_user || '',
            imap_password: '',
            imap_use_ssl: acc.imap_use_ssl ?? true,
            imap_use_tls: acc.imap_use_tls ?? false,
        });
    };

    const loadConfigs = async (focusId?: string) => {
        setLoading(true);
        try {
            const list = await getSmtpConfigs();
            setAccounts(list || []);
            if (list && list.length > 0) {
                const target =
                    (focusId && list.find(a => a.id === focusId)) ||
                    (selectedAccountId && list.find(a => a.id === selectedAccountId)) ||
                    list.find(a => a.is_default) ||
                    list[0];
                populateFormFromAccount(target);
            } else {
                setSelectedAccountId(null);
                setIsCreatingNew(true);
                setForm({ ...emptyForm, is_default: true });
            }
        } catch (error) {
            console.error('Failed to load SMTP configs', error);
        } finally {
            setLoading(false);
        }
    };

    const handleStartNewAccount = () => {
        setSelectedAccountId(null);
        setIsCreatingNew(true);
        setTestResult(null);
        setShowPassword(false);
        setShowImapPassword(false);
        setForm({
            ...emptyForm,
            is_default: accounts.length === 0,
            is_active: true,
        });
    };

    const handleSelectAccount = (acc: SmtpConfigAccount) => {
        setTestResult(null);
        populateFormFromAccount(acc);
    };

    const handleSetDefault = async (acc: SmtpConfigAccount) => {
        setTestResult(null);
        try {
            const updated = await setDefaultSmtpConfigAccount(acc.id);
            await loadConfigs(updated.id);
            setTestResult({
                success: true,
                message: `Conta "${acc.account_label || acc.sender_name}" (${acc.sender_email}) definida como padrão!`,
            });
        } catch (error: any) {
            setTestResult({
                success: false,
                message: error.response?.data?.detail || 'Erro ao definir conta padrão.',
            });
        }
    };

    const handleDeleteAccount = async (acc: SmtpConfigAccount) => {
        const label = `${acc.account_label || acc.sender_name} (${acc.sender_email})`;
        if (
            !window.confirm(
                `Deseja remover a conta de e-mail "${label}"?\n\nTriggers vinculados a ela passarão automaticamente a usar a conta padrão do sistema.`
            )
        ) {
            return;
        }
        setTestResult(null);
        try {
            await deleteSmtpConfigAccount(acc.id);
            const nextList = await getSmtpConfigs();
            setAccounts(nextList || []);
            if (nextList && nextList.length > 0) {
                populateFormFromAccount(nextList[0]);
            } else {
                handleStartNewAccount();
            }
            setTestResult({ success: true, message: `Conta "${label}" removida com sucesso.` });
        } catch (error: any) {
            setTestResult({
                success: false,
                message: error.response?.data?.detail || 'Erro ao remover conta de e-mail.',
            });
        }
    };

    const handleSave = async (e: React.FormEvent) => {
        e.preventDefault();
        setSaving(true);
        setTestResult(null);
        try {
            if (isCreatingNew || !selectedAccountId) {
                const created = await createSmtpConfigAccount({
                    ...form,
                    account_label: form.account_label.trim() || form.sender_name.trim(),
                });
                await loadConfigs(created.id);
                onSaved?.();
                setTestResult({
                    success: true,
                    message: `Nova conta de e-mail "${created.sender_email}" cadastrada com sucesso!`,
                });
            } else {
                const payload: any = {
                    account_label: form.account_label.trim() || form.sender_name.trim(),
                    is_default: form.is_default,
                    is_active: form.is_active,
                    smtp_host: form.smtp_host,
                    smtp_port: form.smtp_port,
                    smtp_user: form.smtp_user,
                    smtp_use_tls: form.smtp_use_tls,
                    smtp_use_ssl: form.smtp_use_ssl,
                    sender_name: form.sender_name,
                    sender_email: form.sender_email,
                    imap_host: form.imap_host,
                    imap_port: form.imap_port,
                    imap_user: form.imap_user,
                    imap_use_ssl: form.imap_use_ssl,
                    imap_use_tls: form.imap_use_tls,
                };
                if (form.smtp_password) {
                    payload.smtp_password = form.smtp_password;
                }
                if (form.imap_password) {
                    payload.imap_password = form.imap_password;
                }
                const updated = await updateSmtpConfigAccount(selectedAccountId, payload);
                await loadConfigs(updated.id);
                onSaved?.();
                setTestResult({
                    success: true,
                    message: `Configurações da conta "${updated.sender_email}" atualizadas com sucesso!`,
                });
            }
        } catch (error: any) {
            setTestResult({
                success: false,
                message: error.response?.data?.detail || 'Erro ao salvar configurações.',
            });
        } finally {
            setSaving(false);
        }
    };

    const handleTest = async () => {
        if (!testEmail.trim()) {
            setTestResult({ success: false, message: 'Informe um e-mail de destino para enviar o teste.' });
            return;
        }
        if (!form.smtp_host.trim() || !form.smtp_user.trim()) {
            setTestResult({
                success: false,
                message: 'Preencha ao menos o Host SMTP e Usuário SMTP antes de testar.',
            });
            return;
        }
        if ((isCreatingNew || !selectedAccountId) && !form.smtp_password) {
            setTestResult({
                success: false,
                message: 'Informe a Senha SMTP para testar esta nova conta antes de salvar.',
            });
            return;
        }

        setTesting(true);
        setTestResult(null);
        try {
            const result = await testSmtpConfig({
                config_id: !isCreatingNew && selectedAccountId ? selectedAccountId : undefined,
                recipient_email: testEmail.trim(),
                smtp_host: form.smtp_host,
                smtp_port: form.smtp_port,
                smtp_user: form.smtp_user,
                smtp_password: form.smtp_password || undefined,
                smtp_use_tls: form.smtp_use_tls,
                smtp_use_ssl: form.smtp_use_ssl,
                sender_name: form.sender_name || form.account_label || 'Cerberus',
                sender_email: form.sender_email || form.smtp_user,
            });
            setTestResult(result);
        } catch (error: any) {
            setTestResult({
                success: false,
                message: error.response?.data?.detail || 'Falha ao testar envio SMTP.',
            });
        } finally {
            setTesting(false);
        }
    };

    const selectedAccount = accounts.find(a => a.id === selectedAccountId) || null;

    if (loading) {
        return (
            <div className="flex items-center justify-center py-12">
                <Loader2 className="w-6 h-6 animate-spin text-brand-primary" />
                <span className="ml-2 text-text-muted">Carregando contas de e-mail...</span>
            </div>
        );
    }

    return (
        <div className="space-y-6">
            {/* Multi-Account List Header + Cards */}
            <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                        <div className="flex items-center gap-2">
                            <h3 className="text-sm font-semibold text-text-primary uppercase tracking-wider">
                                Contas de E-mail Configuradas ({accounts.length})
                            </h3>
                            {accounts.length > 0 ? (
                                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400">
                                    <CheckCircle className="w-3.5 h-3.5" /> Ativo
                                </span>
                            ) : (
                                <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400">
                                    <XCircle className="w-3.5 h-3.5" /> Nenhuma conta
                                </span>
                            )}
                        </div>
                        <p className="text-xs text-text-muted mt-1">
                            Cadastre e teste múltiplos e-mails (ex: Corporativo, Comercial/Vendas) e escolha qual usar em cada Trigger de E-mail.
                        </p>
                    </div>

                    <button
                        type="button"
                        onClick={handleStartNewAccount}
                        className="inline-flex items-center gap-2 px-4 py-2 text-xs font-semibold text-white bg-brand-primary rounded-lg hover:bg-brand-primary/90 transition-all shadow-sm"
                    >
                        <Plus className="w-4 h-4" />
                        Adicionar Novo E-mail
                    </button>
                </div>

                {accounts.length > 0 && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                        {accounts.map(acc => {
                            const isSelected = !isCreatingNew && selectedAccountId === acc.id;
                            return (
                                <div
                                    key={acc.id}
                                    onClick={() => handleSelectAccount(acc)}
                                    className={`cursor-pointer rounded-xl border p-4 transition-all ${
                                        isSelected
                                            ? 'border-brand-primary bg-brand-primary/5 ring-1 ring-brand-primary/30'
                                            : 'border-border-subtle bg-bg-deep/40 hover:border-brand-primary/50'
                                    } ${!acc.is_active ? 'opacity-65' : ''}`}
                                >
                                    <div className="flex items-start justify-between gap-2">
                                        <div className="min-w-0 flex-1">
                                            <div className="flex flex-wrap items-center gap-1.5 mb-1">
                                                <Mail className="w-3.5 h-3.5 text-brand-primary shrink-0" />
                                                <span className="text-sm font-bold text-text-primary truncate">
                                                    {acc.account_label || acc.sender_name}
                                                </span>
                                                {acc.is_default && (
                                                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300">
                                                        <Star className="w-3 h-3 fill-current" /> Padrão
                                                    </span>
                                                )}
                                                <span
                                                    className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                                                        acc.is_active
                                                            ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400'
                                                            : 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                                                    }`}
                                                >
                                                    {acc.is_active ? 'Ativa' : 'Inativa'}
                                                </span>
                                            </div>
                                            <p className="text-xs font-mono text-text-secondary truncate">
                                                {acc.sender_name} &lt;{acc.sender_email}&gt;
                                            </p>
                                            <p className="text-[11px] text-text-muted mt-1">
                                                SMTP: {acc.smtp_host}:{acc.smtp_port}{' '}
                                                ({acc.smtp_use_ssl ? 'SSL' : acc.smtp_use_tls ? 'STARTTLS' : 'Sem criptografia'})
                                                {acc.imap_host ? ` • IMAP: ${acc.imap_host}` : ''}
                                            </p>
                                        </div>

                                        <div
                                            className="flex items-center gap-1 shrink-0"
                                            onClick={e => e.stopPropagation()}
                                        >
                                            {!acc.is_default && (
                                                <button
                                                    type="button"
                                                    onClick={() => handleSetDefault(acc)}
                                                    className="px-2 py-1 text-[11px] font-semibold rounded-lg border border-border-subtle bg-surface text-text-secondary hover:text-amber-700 hover:border-amber-400 transition-colors"
                                                    title="Definir como conta padrão do sistema"
                                                >
                                                    Tornar Padrão
                                                </button>
                                            )}
                                            <button
                                                type="button"
                                                onClick={() => handleSelectAccount(acc)}
                                                className="p-1.5 rounded-lg hover:bg-surface text-text-muted hover:text-brand-primary transition-colors"
                                                title="Editar / Testar esta conta"
                                            >
                                                <Edit2 className="w-3.5 h-3.5" />
                                            </button>
                                            <button
                                                type="button"
                                                onClick={() => handleDeleteAccount(acc)}
                                                className="p-1.5 rounded-lg hover:bg-red-50 text-text-muted hover:text-red-600 dark:hover:bg-red-900/20 transition-colors"
                                                title="Remover conta"
                                            >
                                                <Trash2 className="w-3.5 h-3.5" />
                                            </button>
                                        </div>
                                    </div>
                                </div>
                            );
                        })}
                    </div>
                )}
            </div>

            {/* Result Message Banner */}
            {testResult && (
                <div
                    className={`flex items-center gap-2 px-4 py-3 rounded-lg text-sm font-medium ${
                        testResult.success
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200 dark:bg-emerald-900/20 dark:text-emerald-400 dark:border-emerald-800'
                            : 'bg-red-50 text-red-700 border border-red-200 dark:bg-red-900/20 dark:text-red-400 dark:border-red-800'
                    }`}
                >
                    {testResult.success ? (
                        <CheckCircle className="w-4 h-4 shrink-0" />
                    ) : (
                        <XCircle className="w-4 h-4 shrink-0" />
                    )}
                    <span>{testResult.message}</span>
                </div>
            )}

            {/* Account Form */}
            <form onSubmit={handleSave} className="space-y-6">
                {/* Mode Header & Account Identification */}
                <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-border-subtle">
                        <div>
                            <h3 className="text-sm font-bold text-text-primary uppercase tracking-wider">
                                {isCreatingNew || !selectedAccount
                                    ? 'Nova Conta de E-mail (SMTP / IMAP)'
                                    : `Editando Conta: ${selectedAccount.account_label || selectedAccount.sender_name}`}
                            </h3>
                            <p className="text-xs text-text-muted mt-0.5">
                                {isCreatingNew || !selectedAccount
                                    ? 'Preencha os dados abaixo. Você pode testar o envio antes mesmo de salvar!'
                                    : `E-mail atual: ${selectedAccount.sender_email} — altere os dados ou envie um e-mail de teste abaixo.`}
                            </p>
                        </div>

                        {isCreatingNew && accounts.length > 0 && (
                            <button
                                type="button"
                                onClick={() => populateFormFromAccount(accounts[0])}
                                className="px-3 py-1.5 text-xs font-semibold rounded-lg border border-border-subtle text-text-secondary hover:text-text-primary hover:bg-bg-deep transition-colors"
                            >
                                Cancelar Nova Conta
                            </button>
                        )}
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">
                                Identificação da Conta (Apelido Interno)
                            </label>
                            <input
                                type="text"
                                value={form.account_label}
                                onChange={e => setForm({ ...form, account_label: e.target.value })}
                                placeholder="Ex: Comercial / Vendas, Financeiro, Padrão Corporativo"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                            />
                        </div>

                        <div className="flex flex-wrap items-center gap-6 pt-5">
                            <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                                <input
                                    type="checkbox"
                                    checked={form.is_default}
                                    onChange={e => setForm({ ...form, is_default: e.target.checked })}
                                    className="rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30"
                                />
                                Conta padrão do sistema
                            </label>
                            <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                                <input
                                    type="checkbox"
                                    checked={form.is_active}
                                    onChange={e => setForm({ ...form, is_active: e.target.checked })}
                                    className="rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30"
                                />
                                Conta ativa
                            </label>
                        </div>
                    </div>
                </div>

                {/* Server Settings */}
                <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
                    <h3 className="text-sm font-semibold text-text-primary uppercase tracking-wider">Servidor SMTP</h3>

                    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                        <div className="md:col-span-2">
                            <label className="block text-sm font-medium text-text-secondary mb-1">Host SMTP</label>
                            <input
                                type="text"
                                value={form.smtp_host}
                                onChange={e => setForm({ ...form, smtp_host: e.target.value })}
                                placeholder="smtp.hostinger.com.br ou smtp.gmail.com"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                                required
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">Porta</label>
                            <input
                                type="number"
                                value={form.smtp_port}
                                onChange={e => setForm({ ...form, smtp_port: parseInt(e.target.value) || 587 })}
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                                required
                            />
                        </div>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">Usuário SMTP</label>
                            <input
                                type="text"
                                value={form.smtp_user}
                                onChange={e => setForm({ ...form, smtp_user: e.target.value })}
                                placeholder="vendas@empresa.com.br"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                                required
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">Senha SMTP</label>
                            <div className="relative">
                                <input
                                    type={showPassword ? 'text' : 'password'}
                                    value={form.smtp_password}
                                    onChange={e => setForm({ ...form, smtp_password: e.target.value })}
                                    placeholder={
                                        !isCreatingNew && selectedAccountId
                                            ? '••••••• (manter atual)'
                                            : 'Informe a senha SMTP'
                                    }
                                    className="w-full px-3 py-2 pr-10 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                                    required={isCreatingNew || !selectedAccountId}
                                />
                                <button
                                    type="button"
                                    onClick={() => setShowPassword(!showPassword)}
                                    className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-text-muted hover:text-text-primary"
                                >
                                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                                </button>
                            </div>
                        </div>
                    </div>

                    <div className="flex items-center gap-6">
                        <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                            <input
                                type="checkbox"
                                checked={form.smtp_use_tls}
                                onChange={e =>
                                    setForm({
                                        ...form,
                                        smtp_use_tls: e.target.checked,
                                        smtp_use_ssl: e.target.checked ? false : form.smtp_use_ssl,
                                    })
                                }
                                className="rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30"
                            />
                            STARTTLS (Porta 587)
                        </label>
                        <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                            <input
                                type="checkbox"
                                checked={form.smtp_use_ssl}
                                onChange={e =>
                                    setForm({
                                        ...form,
                                        smtp_use_ssl: e.target.checked,
                                        smtp_use_tls: e.target.checked ? false : form.smtp_use_tls,
                                    })
                                }
                                className="rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30"
                            />
                            SSL (Porta 465)
                        </label>
                    </div>
                </div>

                {/* Sender Settings */}
                <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
                    <h3 className="text-sm font-semibold text-text-primary uppercase tracking-wider">Remetente</h3>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">Nome do Remetente</label>
                            <input
                                type="text"
                                value={form.sender_name}
                                onChange={e => setForm({ ...form, sender_name: e.target.value })}
                                placeholder="Ex: Comercial - Stelmat"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                                required
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">E-mail do Remetente</label>
                            <input
                                type="email"
                                value={form.sender_email}
                                onChange={e => setForm({ ...form, sender_email: e.target.value })}
                                placeholder="vendas@empresa.com.br"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                                required
                            />
                        </div>
                    </div>
                </div>

                {/* IMAP Settings */}
                <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
                    <h3 className="text-sm font-semibold text-text-primary uppercase tracking-wider">
                        Servidor IMAP (Recebimento / Leitura de Bounces - Opcional)
                    </h3>

                    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                        <div className="md:col-span-2">
                            <label className="block text-sm font-medium text-text-secondary mb-1">Host IMAP</label>
                            <input
                                type="text"
                                value={form.imap_host}
                                onChange={e => setForm({ ...form, imap_host: e.target.value })}
                                placeholder="imap.hostinger.com.br ou imap.gmail.com"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">Porta IMAP</label>
                            <input
                                type="number"
                                value={form.imap_port}
                                onChange={e => setForm({ ...form, imap_port: parseInt(e.target.value) || 0 })}
                                placeholder="993"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                            />
                        </div>
                    </div>

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">Usuário IMAP</label>
                            <input
                                type="text"
                                value={form.imap_user}
                                onChange={e => setForm({ ...form, imap_user: e.target.value })}
                                placeholder="vendas@empresa.com.br"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                            />
                        </div>
                        <div>
                            <label className="block text-sm font-medium text-text-secondary mb-1">Senha IMAP</label>
                            <div className="relative">
                                <input
                                    type={showImapPassword ? 'text' : 'password'}
                                    value={form.imap_password}
                                    onChange={e => setForm({ ...form, imap_password: e.target.value })}
                                    placeholder={
                                        !isCreatingNew && selectedAccount?.has_imap_password
                                            ? '•••••••••••• (manter atual)'
                                            : 'Senha do IMAP (opcional)'
                                    }
                                    className="w-full pl-3 pr-10 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                                />
                                <button
                                    type="button"
                                    onClick={() => setShowImapPassword(!showImapPassword)}
                                    className="absolute right-3 top-1/2 -translate-y-1/2 text-text-muted hover:text-text-primary transition-all"
                                >
                                    {showImapPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                                </button>
                            </div>
                        </div>
                    </div>

                    <div className="flex items-center gap-4 pt-1">
                        <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                            <input
                                type="checkbox"
                                checked={form.imap_use_ssl}
                                onChange={e =>
                                    setForm({
                                        ...form,
                                        imap_use_ssl: e.target.checked,
                                        imap_use_tls: e.target.checked ? false : form.imap_use_tls,
                                    })
                                }
                                className="rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30"
                            />
                            SSL (Recomendado)
                        </label>
                        <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                            <input
                                type="checkbox"
                                checked={form.imap_use_tls}
                                onChange={e =>
                                    setForm({
                                        ...form,
                                        imap_use_tls: e.target.checked,
                                        imap_use_ssl: e.target.checked ? false : form.imap_use_ssl,
                                    })
                                }
                                className="rounded border-border-subtle text-brand-primary focus:ring-brand-primary/30"
                            />
                            STARTTLS
                        </label>
                    </div>
                </div>

                {/* Test Connection Section (Available before AND after saving!) */}
                <div className="bg-surface border border-border-subtle rounded-xl p-5 space-y-4">
                    <div>
                        <h3 className="text-sm font-semibold text-text-primary uppercase tracking-wider">
                            Testar Conexão desta Conta
                        </h3>
                        <p className="text-xs text-text-muted mt-0.5">
                            Envia um e-mail de verificação imediato usando os dados preenchidos acima ({form.sender_email || form.smtp_user || 'conta em edição'}).
                        </p>
                    </div>
                    <div className="flex flex-col sm:flex-row sm:items-end gap-3">
                        <div className="flex-1">
                            <label className="block text-sm font-medium text-text-secondary mb-1">
                                E-mail destinatário para teste
                            </label>
                            <input
                                type="email"
                                value={testEmail}
                                onChange={e => setTestEmail(e.target.value)}
                                placeholder="seu-email@exemplo.com.br"
                                className="w-full px-3 py-2 rounded-lg border border-border-subtle bg-bg-deep text-text-primary focus:ring-2 focus:ring-brand-primary/30 focus:border-brand-primary transition-all text-sm"
                            />
                        </div>
                        <button
                            type="button"
                            onClick={handleTest}
                            disabled={testing}
                            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 text-sm font-semibold text-white bg-emerald-600 rounded-lg hover:bg-emerald-700 transition-all disabled:opacity-50 disabled:cursor-not-allowed shrink-0"
                        >
                            {testing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                            Enviar Teste
                        </button>
                    </div>
                </div>

                {/* Save Button */}
                <div className="flex items-center gap-3">
                    <button
                        type="submit"
                        disabled={saving}
                        className="inline-flex items-center gap-2 px-5 py-2.5 text-sm font-semibold text-white bg-brand-primary rounded-lg hover:bg-brand-primary/90 transition-all hover:scale-[1.01] shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                        {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
                        {isCreatingNew || !selectedAccountId
                            ? 'Cadastrar Nova Conta de E-mail'
                            : 'Salvar Alterações da Conta'}
                    </button>
                </div>
            </form>
        </div>
    );
};

export default SmtpConfigForm;
