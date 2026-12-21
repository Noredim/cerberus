import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { CheckCircle2, KeyRound, Loader2, ShieldCheck, XCircle } from 'lucide-react';
import { api } from '../../services/api';

const AcceptInvitePage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';

  const [checking, setChecking] = useState(true);
  const [inviteInfo, setInviteInfo] = useState<{ email: string; suggested_name: string; role: string } | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [name, setName] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    const validate = async () => {
      if (!token) {
        setErrorMsg('Link de convite inválido: token não informado.');
        setChecking(false);
        return;
      }
      try {
        const res = await api.get('/auth/invite-info', { params: { token } });
        setInviteInfo(res.data);
        setName(res.data.suggested_name || '');
      } catch (err: any) {
        setErrorMsg(err?.response?.data?.detail || 'Este link de convite é inválido, expirou ou já foi utilizado.');
      } finally {
        setChecking(false);
      }
    };
    validate();
  }, [token]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);
    if (password.length < 6) {
      setSubmitError('A senha deve ter no mínimo 6 caracteres.');
      return;
    }
    if (password !== confirmPassword) {
      setSubmitError('As senhas digitadas não conferem.');
      return;
    }
    try {
      setSubmitting(true);
      const res = await api.post('/auth/accept-invite', {
        token,
        name: name.trim(),
        password,
        confirm_password: confirmPassword,
      });
      if (res.data?.access_token) {
        sessionStorage.setItem('@Cerberus:token', res.data.access_token);
        api.defaults.headers.common['Authorization'] = `Bearer ${res.data.access_token}`;
      }
      setDone(true);
      setTimeout(() => {
        window.location.href = '/fiscal/homologacao';
      }, 900);
    } catch (err: any) {
      setSubmitError(err?.response?.data?.detail || 'Não foi possível concluir o cadastro de senha.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-bg-deep flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-surface border border-border-subtle rounded-2xl shadow-xl p-6 space-y-5">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-xl bg-teal-500/15 text-teal-600 flex items-center justify-center shrink-0">
            <ShieldCheck className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-lg font-bold text-text-primary">Primeiro Acesso — Homologação 2027</h1>
            <p className="text-xs text-text-muted">Cerberus • Ambiente Contábil &amp; Fiscal</p>
          </div>
        </div>

        {checking ? (
          <div className="py-10 text-center text-sm text-text-muted space-y-2">
            <Loader2 className="w-6 h-6 animate-spin mx-auto text-teal-600" />
            <div>Validando link de convite...</div>
          </div>
        ) : errorMsg ? (
          <div className="bg-rose-500/10 border border-rose-500/30 rounded-xl p-4 space-y-3 text-center">
            <XCircle className="w-8 h-8 text-rose-500 mx-auto" />
            <p className="text-sm font-medium text-rose-700 dark:text-rose-300">{errorMsg}</p>
            <Link
              to="/login"
              className="inline-block px-4 py-2 rounded-lg bg-brand-primary text-white text-xs font-semibold hover:bg-brand-primary/90"
            >
              Ir para o Login
            </Link>
          </div>
        ) : done ? (
          <div className="bg-emerald-500/10 border border-emerald-500/30 rounded-xl p-4 space-y-2 text-center">
            <CheckCircle2 className="w-8 h-8 text-emerald-500 mx-auto" />
            <p className="text-sm font-semibold text-emerald-700 dark:text-emerald-300">
              Senha cadastrada com sucesso! Redirecionando para a Homologação 2027...
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4 text-sm">
            <div className="bg-bg-deep border border-border-subtle rounded-lg px-3 py-2 text-xs">
              <span className="text-text-muted block">E-mail convidado (Role: {inviteInfo?.role})</span>
              <strong className="text-text-primary">{inviteInfo?.email}</strong>
            </div>

            <div>
              <label className="block text-xs font-semibold text-text-muted mb-1">Seu Nome Completo</label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="w-full bg-bg-deep border border-border-subtle rounded-lg px-3 py-2 text-sm text-text-primary outline-none focus:border-teal-600"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-text-muted mb-1">Nova Senha (mín. 6 caracteres)</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Digite sua senha inicial"
                className="w-full bg-bg-deep border border-border-subtle rounded-lg px-3 py-2 text-sm text-text-primary outline-none focus:border-teal-600"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-text-muted mb-1">Confirmar Senha</label>
              <input
                type="password"
                required
                minLength={6}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Repita a senha"
                className="w-full bg-bg-deep border border-border-subtle rounded-lg px-3 py-2 text-sm text-text-primary outline-none focus:border-teal-600"
              />
            </div>

            {submitError && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/30 text-xs text-rose-600">
                {submitError}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-teal-600 text-white font-semibold text-sm hover:bg-teal-700 disabled:opacity-60 cursor-pointer"
            >
              {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : <KeyRound className="w-4 h-4" />}
              {submitting ? 'Salvando...' : 'Definir Senha e Acessar Homologação 2027'}
            </button>
          </form>
        )}
      </div>
    </div>
  );
};

export default AcceptInvitePage;
