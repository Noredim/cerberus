import { api } from '../../../services/api';
import type { Product, ProductCreate, ProductUpdate, MvaLookupResult } from '../types';

export const productApi = {
    list: async (
        params?: {
            q?: string;
            tipo?: string;
            skip?: number;
            limit?: number;
            only_erp_correlated?: boolean;
            empresa_erp?: string;
        },
        options?: { signal?: AbortSignal }
    ) => {
        const response = await api.get<Product[]>('/cadastro/produtos', { params, signal: options?.signal });
        return response.data;
    },

    get: async (id: string) => {
        const response = await api.get<Product>(`/cadastro/produtos/${id}`);
        return response.data;
    },

    create: async (data: ProductCreate) => {
        const response = await api.post<Product>('/cadastro/produtos', data);
        return response.data;
    },

    update: async (id: string, data: ProductUpdate) => {
        const response = await api.put<Product>(`/cadastro/produtos/${id}`, data);
        return response.data;
    },

    delete: async (id: string) => {
        await api.delete(`/cadastro/produtos/${id}`);
    },

    previewMva: async (ncm: string, company_id: string, finalidade: string) => {
        const response = await api.get<MvaLookupResult>('/cadastro/produtos/mva-preview', {
            params: { ncm, company_id, finalidade }
        });
        return response.data;
    },

    checkBenefits: async (ncm: string) => {
        const response = await api.get<any[]>(`/ncm/check-benefits/${ncm}`);
        return response.data;
    },

    getBudgets: async (productId: string) => {
        const response = await api.get<any[]>(`/cadastro/produtos/${productId}/budgets`);
        return response.data;
    },

    createManualBudget: async (productId: string, data: any) => {
        const response = await api.post(`/cadastro/produtos/${productId}/budgets/manual`, data);
        return response.data;
    },

    reclassifyIbsCbsBatch: async () => {
        const response = await api.post<{
            total_analisados: number;
            ncm_atualizados_inside: number;
            validados_rfb: number;
            ja_validados: number;
            ncm_invalidos_rfb: number;
            classificados_matriz: number;
            sem_ncm_nbs: number;
            com_saldo_sem_ncm: number;
            sem_regra_matriz: number;
            pendencias: Array<{
                product_id: string;
                codigo: string;
                nome: string;
                codigo_service?: number | null;
                ncm_codigo?: string | null;
                motivo: string;
            }>;
            pendencias_saldo_sem_ncm: Array<{
                product_id: string;
                codigo: string;
                nome: string;
                codigo_service?: number | null;
                saldo: number;
                motivo: string;
            }>;
        }>('/cadastro/produtos/ibscbs/reclassify-batch');
        return response.data;
    }
};
