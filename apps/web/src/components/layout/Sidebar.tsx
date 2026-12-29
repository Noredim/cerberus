import React, { useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
    LayoutDashboard,
    Settings,
    Users,
    BarChart3,
    Menu,
    ChevronLeft,
    LogOut,
    ChevronDown,
    ChevronRight,
    FileText,
    Briefcase,
    ShieldCheck,
    Megaphone
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useAuth } from '../../contexts/AuthContext';
import { UserProfileModal } from '../modals/UserProfileModal';

interface SidebarProps {
    isOpen: boolean;
    toggle: () => void;
}

const Sidebar: React.FC<SidebarProps> = ({ isOpen, toggle }) => {
    const { user, logout } = useAuth();
    const navigate = useNavigate();
    const location = useLocation();

    const isEngenhariaPreco = user?.roles?.includes('ENGENHARIA_PRECO') && !user?.roles?.includes('ADMIN');
    const isFiscal = user?.roles?.includes('FISCAL') && !user?.roles?.includes('ADMIN');
    const isMarketing = user?.roles?.includes('MARKETING') && !user?.roles?.includes('ADMIN');
    const isHomologacao = user?.roles?.includes('HOMOLOGACAO') && !user?.roles?.includes('ADMIN') && !user?.roles?.includes('FISCAL');
    const isAnalistaCadastro = Boolean(user?.is_analista_cadastro);

    const [expandedMenus, setExpandedMenus] = useState<Record<string, boolean>>(() => {
        const initial: Record<string, boolean> = {};
        if (isMarketing || window.location.pathname.startsWith('/marketing')) {
            initial['Marketing'] = true;
        }
        if (isHomologacao || window.location.pathname.startsWith('/fiscal')) {
            initial['Fiscal'] = true;
        }
        return initial;
    });
    const [isProfileModalOpen, setIsProfileModalOpen] = useState(false);

    const toggleMenu = (label: string) => {
        setExpandedMenus(prev => ({ ...prev, [label]: !prev[label] }));
    };

    const rawMenuItems = [
        { icon: LayoutDashboard, label: 'Painel Geral', path: '/' },
        {
            icon: ShieldCheck,
            label: 'Segurança',
            path: '/seguranca',
            subItems: [
                { label: 'Usuário', path: '/cadastros/usuarios' },
                { label: 'Perfil', path: '/seguranca/perfil' },
                { label: 'Empresas', path: '/empresas' },
                { label: 'Mensageria', path: '/seguranca/mensageria' },
                { label: 'Backup do Sistema', path: '/seguranca/backup' },
            ]
        },
        {
            icon: Users,
            label: 'Cadastro',
            path: '/cadastros',
            subItems: [
                { label: 'Estados', path: '/cadastros/estados' },
                { label: 'Municípios', path: '/cadastros/municipios' },
                { label: 'Cargos', path: '/cadastros/cargos' },
                { label: 'Profissionais', path: '/cadastros/profissionais' },
                { label: 'Hora/Homem', path: '/cadastros/hora-homem' },
                { label: 'Serviços Próprios', path: '/cadastros/servicos-proprios' },
                { label: 'Serviços HST', path: '/cadastros/servicos-hst' },
                { label: 'NCM', path: '/ncms' },
                { label: 'NCM ST', path: '/cadastros/ncm-st' },
                { label: 'Tabela TIPI', path: '/cadastros/tipi' },
                { label: 'Produtos', path: '/cadastro/produtos' },
                { label: 'Benefícios fiscais', path: '/beneficios' },
                { label: 'Reforma Tributária (IBS/CBS)', path: '/cadastros/ibscbs' },
                { label: 'Formas de Pagamento', path: '/cadastros/formas-pagamento' },
                { label: 'Modelos de Documentos', path: '/cadastros/modelos-documentos' },
            ]
        },
        {
            icon: Briefcase,
            label: 'Comercial',
            path: '/comercial',
            subItems: [
                { label: 'Leads', path: '/comercial/leads' },
                { label: 'Clientes', path: '/cadastros/clientes' },
                { label: 'Fornecedores', path: '/cadastros/fornecedores' },
                { label: 'Kits (oportunidades)', path: '/cadastros/kits' },
                { label: 'Orçamento de compra', path: '/orcamentos-compras' },
                { label: 'Oportunidades', path: '/orcamentos-vendas' },
                { label: 'Vendas Express', path: '/comercial/vendas-express' },
                ...(isAnalistaCadastro ? [{ label: 'Análise de Cliente', path: '/comercial/analise-clientes' }] : []),
                { label: 'Propostas de Venda', path: '/comercial/propostas' },
                { label: 'Licitações', path: '/comercial/licitacoes' },
                { label: 'Comparativos de soluções', path: '/comercial/comparativos' },
                { label: 'Marketing / LPs', path: '/marketing' },
            ]
        },
        {
            icon: Megaphone,
            label: 'Marketing',
            path: '/marketing',
            subItems: [
                { label: 'Campanhas & LPs', path: '/marketing' },
                { label: 'Nova Campanha', path: '/marketing/campanhas/nova' },
            ]
        },
        {
            icon: FileText,
            label: 'Fiscal',
            path: '/fiscal',
            subItems: [
                { label: 'Análise de NF-e', path: '/fiscal/analise-nfe' },
                { label: 'Apuração Assistida', path: '/fiscal/apuracao-assistida' },
                { label: 'Homologação 2027', path: '/fiscal/homologacao' },
                { label: 'Acompanhamento Mensal', path: '/fiscal/acompanhamento-nfe' },
                { label: 'Recuperação de Impostos', path: '/fiscal/recuperacao-impostos' },
            ]
        },
        {
            icon: BarChart3,
            label: 'Relatórios',
            path: '/relatorios',
            subItems: [
                { label: 'Dashboards', path: '/dashboards' },
                { label: 'Kit Analítico', path: '/relatorios/kit-analitico' }
            ]
        },
        { icon: Settings, label: 'Configurações', path: '/settings' },
    ];

    const menuItems = React.useMemo(() => {
        if (isEngenhariaPreco) {
            return rawMenuItems
                .map(item => {
                    if (item.label === 'Cadastro') {
                        return {
                            ...item,
                            subItems: item.subItems?.filter(sub => 
                                ['Produtos', 'Serviços Próprios'].includes(sub.label)
                            )
                        };
                    }
                    if (item.label === 'Comercial') {
                        return {
                            ...item,
                            subItems: item.subItems?.filter(sub => 
                                [
                                    'Leads',
                                    'Clientes', 
                                    'Fornecedores', 
                                    'Kits (oportunidades)', 
                                    'Orçamento de compra', 
                                    'Oportunidades', 
                                    'Vendas Express',
                                    'Análise de Cliente',
                                    'Propostas de Venda',
                                    'Comparativos de soluções',
                                    'Licitações'
                                ].includes(sub.label)
                            )
                        };
                    }
                    return null;
                })
                .filter((item): item is NonNullable<typeof item> => item !== null && (!item.subItems || item.subItems.length > 0));
        }
        if (isFiscal) {
            return rawMenuItems
                .map(item => {
                    if (item.label === 'Painel Geral' || item.label === 'Configurações') {
                        return item;
                    }
                    if (item.label === 'Cadastro') {
                        return {
                            ...item,
                            subItems: item.subItems?.filter(sub => 
                                ['Produtos'].includes(sub.label)
                            )
                        };
                    }
                    if (item.label === 'Comercial' && isAnalistaCadastro) {
                        return {
                            ...item,
                            subItems: item.subItems?.filter(sub =>
                                ['Análise de Cliente'].includes(sub.label)
                            )
                        };
                    }
                    if (item.label === 'Fiscal') {
                        return {
                            ...item,
                            subItems: item.subItems?.filter(sub => 
                                ['Análise de NF-e', 'Apuração Assistida', 'Homologação 2027', 'Acompanhamento Mensal', 'Recuperação de Impostos'].includes(sub.label)
                            )
                        };
                    }
                    return null;
                })
                .filter((item): item is NonNullable<typeof item> => item !== null && (!item.subItems || item.subItems.length > 0));
        }
        if (isHomologacao) {
            return rawMenuItems
                .map(item => {
                    if (item.label === 'Fiscal') {
                        return {
                            ...item,
                            subItems: item.subItems?.filter(sub => sub.label === 'Homologação 2027')
                        };
                    }
                    return null;
                })
                .filter((item): item is NonNullable<typeof item> => item !== null && (!item.subItems || item.subItems.length > 0));
        }
        if (isMarketing) {
            return rawMenuItems
                .map(item => {
                    if (item.label === 'Marketing') return item;
                    if (item.label === 'Comercial' && isAnalistaCadastro) {
                        return {
                            ...item,
                            subItems: item.subItems?.filter(sub => ['Análise de Cliente'].includes(sub.label))
                        };
                    }
                    return null;
                })
                .filter((item): item is NonNullable<typeof item> => item !== null && (!item.subItems || item.subItems.length > 0));
        }
        return rawMenuItems;
    }, [isEngenhariaPreco, isFiscal, isHomologacao, isMarketing, isAnalistaCadastro]);

    return (
        <motion.aside
            initial={false}
            animate={{ width: isOpen ? 256 : 64 }}
            className="bg-surface h-screen sticky top-0 flex flex-col transition-all duration-300 z-50 border-r border-border-subtle shadow-sm overflow-hidden print:hidden"
        >
            <div className="h-16 flex items-center justify-between px-4 bg-brand-primary text-white shrink-0">
                <div className="flex items-center gap-2 overflow-hidden">
                    <img src="/cerberus-logo.png" alt="Cerberus" className="w-8 h-8 object-contain rounded bg-white p-0.5 shrink-0" />
                    {isOpen && (
                        <motion.span
                            initial={{ opacity: 0 }}
                            animate={{ opacity: 1 }}
                            className="text-lg font-bold tracking-wide whitespace-nowrap"
                        >
                            CERBERUS
                        </motion.span>
                    )}
                </div>
                <button
                    onClick={toggle}
                    className="p-1.5 rounded-md hover:bg-white/15 transition-colors cursor-pointer shrink-0"
                >
                    {isOpen ? <ChevronLeft className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
                </button>
            </div>

            <nav className="flex-1 px-4 py-6 space-y-2 overflow-y-auto custom-scrollbar">
                {menuItems.map((item) => {
                    const isActive = location.pathname === item.path || (item.subItems && item.subItems.some(sub => location.pathname === sub.path || (sub.path !== '/marketing' && location.pathname.startsWith(sub.path + '/'))));
                    const isExpanded = expandedMenus[item.label] ?? (item.label === 'Marketing' && isMarketing);

                    return (
                        <div key={item.label} className="space-y-1">
                            <div
                                onClick={() => {
                                    if (item.subItems) {
                                        if (!isOpen) toggle();
                                        toggleMenu(item.label);
                                    } else {
                                        navigate(item.path);
                                    }
                                }}
                                className={`flex items-center gap-3 p-2.5 rounded-md cursor-pointer transition-colors group ${isActive ? 'bg-brand-primary/10 text-brand-primary font-semibold' : 'text-text-muted hover:text-text-primary hover:bg-bg-deep'}`}
                            >
                                <item.icon className={`w-5 h-5 shrink-0 ${isActive ? 'text-brand-primary' : 'text-text-muted group-hover:text-text-primary'}`} />
                                {isOpen && (
                                    <div className="flex flex-1 items-center justify-between">
                                        <motion.span
                                            initial={{ opacity: 0 }}
                                            animate={{ opacity: 1 }}
                                            className="whitespace-nowrap text-[15px]"
                                        >
                                            {item.label}
                                        </motion.span>
                                        {item.subItems && (
                                            isExpanded ? <ChevronDown className="w-4 h-4 text-text-muted" /> : <ChevronRight className="w-4 h-4 text-text-muted" />
                                        )}
                                    </div>
                                )}
                            </div>

                            <AnimatePresence>
                                {isOpen && item.subItems && isExpanded && (
                                    <motion.div
                                        initial={{ opacity: 0, height: 0 }}
                                        animate={{ opacity: 1, height: 'auto' }}
                                        exit={{ opacity: 0, height: 0 }}
                                        className="pl-11 border-l border-border-subtle ml-[22px] space-y-1 mt-1 overflow-hidden"
                                    >
                                        {item.subItems.map(sub => {
                                            const isSubActive = sub.path === '/marketing'
                                                ? (location.pathname === '/marketing' || location.pathname === '/marketing/campanhas')
                                                : (location.pathname === sub.path || location.pathname.startsWith(sub.path + '/'));
                                            return (
                                                <div
                                                    key={sub.label}
                                                    onClick={() => navigate(sub.path)}
                                                    className={`py-1.5 text-sm cursor-pointer transition-colors relative before:content-[''] before:absolute before:left-[-12px] before:top-1/2 before:-translate-y-1/2 before:w-1.5 before:h-[1px] before:bg-border-subtle ${isSubActive ? 'text-brand-primary font-semibold' : 'text-text-muted hover:text-brand-primary'}`}
                                                >
                                                    {sub.label}
                                                </div>
                                            )
                                        })}
                                    </motion.div>
                                )}
                            </AnimatePresence>
                        </div>
                    )
                })}
            </nav>

            <div className="p-3 border-t border-border-subtle flex flex-col gap-2 shrink-0">
                {user && (
                    <div 
                        className="flex items-center gap-3 px-2 py-2 cursor-pointer hover:bg-bg-deep rounded-md transition-colors"
                        onClick={() => setIsProfileModalOpen(true)}
                        title="Abrir Perfil"
                    >
                        <img 
                            src={user.profile_picture || '/default-avatar.png'} 
                            alt="User" 
                            className="w-8 h-8 rounded-full object-cover bg-surface border border-border-subtle shrink-0" 
                            onError={(e) => {
                                // Fallback to a single letter if no image
                                e.currentTarget.style.display = 'none';
                                e.currentTarget.parentElement!.querySelector('.fallback-initial')!.classList.remove('hidden');
                            }}
                        />
                        <div className="hidden fallback-initial w-8 h-8 rounded-full bg-brand-primary text-white flex-shrink-0 flex items-center justify-center font-bold text-sm">
                            {user.name.charAt(0).toUpperCase()}
                        </div>
                        
                        {isOpen && (
                            <div className="flex flex-col min-w-0">
                                <span className="text-sm font-semibold text-text-primary truncate">{user.name}</span>
                                <span className="text-xs text-text-muted truncate">{user.email}</span>
                            </div>
                        )}
                    </div>
                )}
                <button
                    onClick={logout}
                    className="w-full flex items-center justify-start gap-3 p-2.5 rounded-md hover:bg-brand-danger/10 text-text-muted hover:text-brand-danger transition-colors cursor-pointer"
                    title="Sair da conta"
                >
                    <LogOut className="w-5 h-5 shrink-0" />
                    {isOpen && <span className="font-semibold whitespace-nowrap text-[15px]">Sair</span>}
                </button>
            </div>

            {isOpen && (
                <div className="p-3 border-t border-border-subtle shrink-0">
                    <div className="flex items-center justify-center gap-1.5 opacity-50">
                        <span className="text-[10px] text-text-muted whitespace-nowrap">Powered by</span>
                        <img src="/warslab-logo.png" alt="Wars Lab" className="h-3.5 w-auto" />
                    </div>
                </div>
            )}

            <UserProfileModal 
                isOpen={isProfileModalOpen} 
                onClose={() => setIsProfileModalOpen(false)} 
            />
        </motion.aside>
    );
};

export default Sidebar;
