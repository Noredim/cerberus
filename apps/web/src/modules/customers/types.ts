export type CustomerType = 'PRIVADO' | 'PUBLICO';
export type CustomerEsfera = 'MUNICIPAL' | 'ESTADUAL' | 'FEDERAL' | 'AUTARQUIA';

export interface Customer {
    id: string;
    tenant_id: string;
    codigo_cliente_service?: number | null;
    cnpj: string;
    razao_social: string;
    nome_fantasia?: string;
    email?: string;
    telefone?: string;
    tipo: CustomerType;
    esfera?: CustomerEsfera;
    cep?: string;
    logradouro?: string;
    numero?: string;
    complemento?: string;
    bairro?: string;
    municipality_id?: string;
    state_id?: string;
    active: boolean;
    simples_optante?: boolean | null;
    simples_data_opcao?: string | null;
    simples_data_exclusao?: string | null;
    simei_optante?: boolean | null;
    simei_data_opcao?: string | null;
    simei_data_exclusao?: string | null;
    situacao_cadastral?: string | null;
    data_situacao?: string | null;
    motivo_situacao?: string | null;
    situacao_especial?: string | null;
    data_situacao_especial?: string | null;
    efr?: string | null;
    rfb_ultima_atualizacao?: string | null;
    created_at: string;
    updated_at: string;
}

export interface CustomerCreate {
    codigo_cliente_service?: number | null;
    cnpj: string;
    razao_social: string;
    nome_fantasia?: string;
    email?: string;
    telefone?: string;
    tipo: CustomerType;
    esfera?: CustomerEsfera;
    cep?: string;
    logradouro?: string;
    numero?: string;
    complemento?: string;
    bairro?: string;
    municipality_id?: string;
    state_id?: string;
}

export interface CustomerUpdate {
    codigo_cliente_service?: number | null;
    razao_social?: string;
    nome_fantasia?: string;
    email?: string;
    telefone?: string;
    tipo?: CustomerType;
    esfera?: CustomerEsfera;
    cep?: string;
    logradouro?: string;
    numero?: string;
    complemento?: string;
    bairro?: string;
    municipality_id?: string;
    state_id?: string;
    active?: boolean;
}
