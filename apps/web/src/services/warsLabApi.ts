import { api } from './api';

export interface WarsLabConfig {
  company_id: string;
  inbound_url: string;
  inbound_header_name: string;
  has_inbound_credentials: boolean;
  inbound_key_preview?: string | null;
  outbound_return_url?: string | null;
  has_outbound_credentials: boolean;
  segment_team_map: Record<string, string | null>;
  default_sales_team_id?: string | null;
  default_payment_method_id?: string | null;
  is_active: boolean;
}

export interface WarsLabGeneratedCredentials {
  header_name: string;
  api_key: string;
  bearer_token: string;
  inbound_url: string;
  key_preview: string;
}

export interface WarsLabLogItem {
  id: string;
  direction: 'INBOUND' | 'OUTBOUND';
  endpoint: string;
  http_method: string;
  status_code?: number | null;
  idempotency_key?: string | null;
  id_externo?: string | null;
  request_payload?: any;
  response_payload?: any;
  latency_ms?: number | null;
  error_message?: string | null;
  created_at: string;
}

export const warsLabApi = {
  getConfig: async (): Promise<WarsLabConfig> => {
    const res = await api.get('/integrations/wars-lab/config');
    return res.data;
  },
  updateConfig: async (payload: {
    inbound_header_name: string;
    outbound_return_url?: string | null;
    outbound_key?: string | null;
    outbound_token?: string | null;
    segment_team_map: Record<string, string | null>;
    default_sales_team_id?: string | null;
    default_payment_method_id?: string | null;
    is_active: boolean;
  }): Promise<WarsLabConfig> => {
    const res = await api.put('/integrations/wars-lab/config', payload);
    return res.data;
  },
  generateCredentials: async (): Promise<WarsLabGeneratedCredentials> => {
    const res = await api.post('/integrations/wars-lab/config/generate-credentials');
    return res.data;
  },
  getLogs: async (limit = 40): Promise<WarsLabLogItem[]> => {
    const res = await api.get('/integrations/wars-lab/logs', { params: { limit } });
    return res.data;
  },
  sendReturn: async (budgetId: string, status = 'precificado', observacao?: string) => {
    const res = await api.post(`/integrations/wars-lab/oportunidades/${budgetId}/send-return`, {
      status,
      observacao,
    });
    return res.data;
  },
  testConnection: async (payload?: {
    outbound_return_url?: string;
    outbound_key?: string;
    outbound_token?: string;
  }) => {
    const res = await api.post('/integrations/wars-lab/config/test-connection', payload || {});
    return res.data;
  },
};
