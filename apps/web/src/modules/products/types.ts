export type ProductType = 'EQUIPAMENTO' | 'SERVICO' | 'LICENCA';
export type ProductFinalidade = 'REVENDA' | 'ATIVO';

export interface ProductFormData {
    company_id: string;
    codigo_service?: number | null;
    nome: string;
    descricao?: string;
    tipo: ProductType;
    finalidade: ProductFinalidade;
    unidade?: string;
    categoria?: string;
    marca?: string;
    modelo?: string;
    part_number?: string;
    ncm_codigo?: string;
    cest_codigo?: string;
    cmt_codigo?: string;
    ativo: boolean;
    suppliers: ProductSupplier[];
    vlr_referencia_revenda?: number | null;
    vlr_referencia_uso_consumo?: number | null;
    data_atualizacao_revenda?: string | null;
    data_atualizacao_uso_consumo?: string | null;
    origem_valor_uso_consumo?: string | null;
    inside_last_sync_at?: string | null;
    inside_cached_custo?: number | null;
    inside_cached_saldo?: number | null;
    inside_cached_preco?: number | null;
    inside_cached_raw?: any | null;
    data_ultima_entrada?: string | null;
}

export interface ProductSupplier {
    id?: string;
    supplier_id: string;
    codigo_externo: string;
    unidade: string;
    fator_conversao: string;
}

export interface Product {
    id: string;
    tenant_id: string;
    company_id: string;
    codigo: string;
    codigo_service?: number | null;
    nome: string;
    descricao?: string;
    tipo: ProductType;
    finalidade: ProductFinalidade;
    unidade?: string;
    categoria?: string;
    marca?: string;
    modelo?: string;
    part_number?: string;
    ncm_codigo?: string;
    cest_codigo?: string;
    cmt_codigo?: string;
    ativo: boolean;
    created_at: string;
    updated_at: string;
    suppliers?: ProductSupplier[];
    vlr_referencia_revenda?: number | null;
    vlr_referencia_uso_consumo?: number | null;
    orcamento_referencia_revenda_id?: string | null;
    orcamento_referencia_uso_consumo_id?: string | null;
    data_atualizacao_revenda?: string | null;
    data_atualizacao_uso_consumo?: string | null;
    origem_valor_uso_consumo?: string | null;
    inside_last_sync_at?: string | null;
    inside_cached_custo?: number | null;
    inside_cached_saldo?: number | null;
    inside_cached_preco?: number | null;
    inside_cached_raw?: any | null;
    data_ultima_entrada?: string | null;
    ultimo_preco_compra?: number | null;
    data_ultimo_preco?: string | null;
    correlated_product_id?: string | null;
    inside_stocks?: ProductInsideStock[];
    ibscbs_enquadramento?: IbsCbsProductEnquadramento | null;
}

export interface IbsCbsProductEnquadramento {
    ncm_codigo?: string | null;
    nbs_codigo?: string | null;
    origem_ncm: string;
    inside_ncm?: string | null;
    evidencia_status: string;
    cst_codigo?: string | null;
    cclasstrib_codigo?: string | null;
    ccredpres_codigo?: string | null;
    regra_matriz_id?: string | null;
    regra_matriz_descricao?: string | null;
    aliquota_2026_total: number;
    aliquota_2027_cbs: number;
    aliquota_2027_ibs: number;
    aliquota_2027_total: number;
}

export interface ProductInsideStock {
    id: string;
    product_id: string;
    empresa_erp: string;
    tipo_estoque: string;
    cod_estoque?: string | null;
    cod_produto_erp: number;
    saldo: number;
    custo: number;
    preco: number;
    data_ultima_entrada?: string | null;
    last_sync_at: string;
    raw_data?: any;
}

export interface ProductCreate {
    company_id: string;
    codigo_service?: number | null;
    nome: string;
    descricao?: string;
    tipo: ProductType;
    finalidade: ProductFinalidade;
    unidade?: string;
    categoria?: string;
    marca?: string;
    modelo?: string;
    ncm_codigo?: string;
    cest_codigo?: string;
    cmt_codigo?: string;
    ativo: boolean;
}

export interface ProductUpdate extends Partial<ProductCreate> {
    suppliers?: { supplier_id: string; codigo_externo: string; unidade: string; fator_conversao: string; }[];
}

export interface MvaLookupResult {
    found: boolean;
    mva_percent?: number;
    ncm_base?: string;
    description?: string;
}
