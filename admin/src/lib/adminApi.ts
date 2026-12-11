import { adminJson } from "./auth";

export const adminApi = {
  getOverview: (days = 30, tenantId?: number) => {
    const qs = new URLSearchParams({ days: String(days) });
    if (tenantId) qs.set("tenant_id", String(tenantId));
    return adminJson(`/api/admin/overview?${qs.toString()}`);
  },
  getTenants: (search = "", status = "") => {
    const qs = new URLSearchParams();
    if (search) qs.set("search", search);
    if (status) qs.set("status", status);
    const s = qs.toString();
    return adminJson(`/api/admin/tenants${s ? `?${s}` : ""}`);
  },
  createTenant: (body: { name: string; slug?: string; plan: string; limits?: Record<string, any> }) =>
    adminJson("/api/admin/tenants", { method: "POST", body: JSON.stringify(body) }),
  getTenantDetail: (id: number) => adminJson(`/api/admin/tenants/${id}`),
  patchTenant: (id: number, body: { name?: string; plan?: string; status?: string; limits?: Record<string, any> }) =>
    adminJson(`/api/admin/tenants/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteTenant: (id: number) => adminJson(`/api/admin/tenants/${id}`, { method: "DELETE" }),

  getUsers: (search = "") => {
    const qs = search ? `?search=${encodeURIComponent(search)}` : "";
    return adminJson(`/api/admin/users${qs}`);
  },
  patchUser: (id: number, body: { status?: string; is_platform_admin?: boolean; display_name?: string }) =>
    adminJson(`/api/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  revokeUserSessions: (id: number) => adminJson(`/api/admin/users/${id}/sessions`, { method: "DELETE" }),

  getAssistants: (tenantId?: number) => {
    const qs = tenantId ? `?tenant_id=${tenantId}` : "";
    return adminJson(`/api/admin/assistants${qs}`);
  },
  revokeApiKey: (keyId: number, tenantId: number) =>
    adminJson(`/api/admin/api-keys/${keyId}?tenant_id=${tenantId}`, { method: "DELETE" }),

  getKnowledge: (tenantId?: number) => {
    const qs = tenantId ? `?tenant_id=${tenantId}` : "";
    return adminJson(`/api/admin/knowledge${qs}`);
  },
  getQueries: (limit = 60, tenantId?: number) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (tenantId) qs.set("tenant_id", String(tenantId));
    return adminJson(`/api/admin/queries?${qs.toString()}`);
  },
  getConnectors: (tenantId?: number) => {
    const qs = tenantId ? `?tenant_id=${tenantId}` : "";
    return adminJson(`/api/admin/connectors${qs}`);
  },
  getAudit: (limit = 120) => adminJson(`/api/admin/audit?limit=${limit}`),
  getSystem: () => adminJson("/api/admin/system"),
  getLlmSettings: () => adminJson("/api/admin/llm-settings"),
  updateLlmSettings: (body: { gemini_api_key?: string; gemini_model?: string; clear_api_key?: boolean }) =>
    adminJson("/api/admin/llm-settings", { method: "PUT", body: JSON.stringify(body) }),
};
