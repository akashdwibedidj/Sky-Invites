const API_BASE = import.meta.env.VITE_API_URL || '';
const ADMIN_TOKEN_KEY = 'sky_admin_token';

function authHeaders(): HeadersInit {
  const token = localStorage.getItem(ADMIN_TOKEN_KEY);
  return {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function adminFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}/api/admin${path}`, {
    ...init,
    headers: {
      ...authHeaders(),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || `Admin request failed (${res.status})`);
  }
  return res.json();
}

export interface AdminOverview {
  totalUsers: number;
  totalInvitations: number;
  totalOrders: number;
  paidRevenuePaise: number;
  totalCreditsIssued: number;
  leadsCount: number;
  waitlistCount: number;
  contactCount: number;
  enquiryCount: number;
}

export interface AdminUserItem {
  id: string;
  name: string;
  email: string;
  accountType: string;
  isAdmin: boolean;
  imageCredits: number;
  videoCredits: number;
  createdAt: string | null;
}

export interface AdminOrderItem {
  id: string;
  userId: string;
  packId: string;
  amountPaise: number;
  credits: number;
  status: string;
  createdAt: string | null;
}

export interface AdminInvitationItem {
  id: string;
  userId: string | null;
  type: string | null;
  status: string | null;
  failedScenes: number;
  createdAt: string | null;
}

export interface AdminLeadsResponse {
  waitlist: { id: number; email: string; createdAt: string | null }[];
  contacts: { id: number; name: string; email: string; subject: string | null; message: string; createdAt: string | null }[];
  enquiries: { id: number; name: string; email: string; company: string | null; message: string; createdAt: string | null }[];
}

export interface AdminAuditLogItem {
  id: number;
  adminId: string | null;
  action: string;
  targetType: string;
  targetId: string | null;
  details: Record<string, unknown> | null;
  createdAt: string | null;
}

export const adminApi = {
  isLoggedIn: () => Boolean(localStorage.getItem(ADMIN_TOKEN_KEY)),
  logout: () => localStorage.removeItem(ADMIN_TOKEN_KEY),
  login: async (email: string, password: string) => {
    const res = await adminFetch<{ access_token: string; email: string }>('/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    localStorage.setItem(ADMIN_TOKEN_KEY, res.access_token);
    return res;
  },
  getOverview: () => adminFetch<AdminOverview>('/overview'),
  listUsers: (q = '', limit = 25, offset = 0) =>
    adminFetch<{ total: number; items: AdminUserItem[] }>(
      `/users?q=${encodeURIComponent(q)}&limit=${limit}&offset=${offset}`
    ),
  adjustCredits: (userId: string, creditType: 'image' | 'video', amount: number, reason: string) =>
    adminFetch<{ userId: string; creditType: 'image' | 'video'; credits: number }>(
      `/users/${encodeURIComponent(userId)}/credits`,
      {
        method: 'POST',
        body: JSON.stringify({ credit_type: creditType, amount, reason }),
      }
    ),
  impersonateUser: (userId: string) =>
    adminFetch<{ access_token: string; token_type: string; user: AdminUserItem }>(
      `/users/${encodeURIComponent(userId)}/impersonate`,
      { method: 'POST' }
    ),
  setAdminRole: (userId: string, isAdmin: boolean) =>
    adminFetch<{ userId: string; isAdmin: boolean }>(`/users/${encodeURIComponent(userId)}/admin`, {
      method: 'PATCH',
      body: JSON.stringify({ is_admin: isAdmin }),
    }),
  listOrders: (limit = 25, offset = 0) =>
    adminFetch<{ total: number; items: AdminOrderItem[] }>(`/orders?limit=${limit}&offset=${offset}`),
  listInvitations: (limit = 25, offset = 0) =>
    adminFetch<{ total: number; items: AdminInvitationItem[] }>(`/invitations?limit=${limit}&offset=${offset}`),
  listLeads: (limit = 25) => adminFetch<AdminLeadsResponse>(`/leads?limit=${limit}`),
  listAuditLogs: (limit = 50, offset = 0) =>
    adminFetch<{ total: number; items: AdminAuditLogItem[] }>(`/audit-logs?limit=${limit}&offset=${offset}`),
};
