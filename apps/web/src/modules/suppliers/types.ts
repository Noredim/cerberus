export interface Supplier {
    id: string;
    cnpj: string;
    razao_social: string;
    nome_fantasia?: string;
    email?: string;
    telefone?: string;
    cep?: string;
    logradouro?: string;
    numero?: string;
    complemento?: string;
    bairro?: string;
    municipality_id?: string;
    state_id?: string;
    uf?: string | null;
    active: boolean;
    crt?: string | null;
    forma_apuracao_ibscbs?: string | null;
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
    ultima_atualizacao?: string | null;
    created_at: string;
    updated_at: string;
}

export interface SupplierCreate {
    cnpj: string;
    razao_social: string;
    nome_fantasia?: string;
    email?: string;
    telefone?: string;
    cep?: string;
    logradouro?: string;
    numero?: string;
    complemento?: string;
    bairro?: string;
    municipality_id?: string;
    state_id?: string;
}

export interface SupplierUpdate extends Partial<SupplierCreate> {
    active?: boolean;
}
