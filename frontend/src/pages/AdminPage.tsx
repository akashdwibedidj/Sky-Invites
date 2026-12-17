import React, { useEffect, useState } from 'react';
import {
  adminApi,
  AdminAuditLogItem,
  AdminCreateUserInput,
  AdminInvitationItem,
  AdminLeadsResponse,
  AdminOrderItem,
  AdminOverview,
  AdminUserItem,
} from '../services/adminApi';
import { AdminSiteContentTab } from './AdminSiteContentTab';

type Tab = 'overview' | 'users' | 'orders' | 'invitations' | 'leads' | 'audit' | 'site-content';

export const AdminPage: React.FC = () => {
  const [authed, setAuthed] = useState(adminApi.isLoggedIn());
  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [loginError, setLoginError] = useState<string | null>(null);

  const [tab, setTab] = useState<Tab>('overview');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [overview, setOverview] = useState<AdminOverview | null>(null);
  const [users, setUsers] = useState<AdminUserItem[]>([]);
  const [userQuery, setUserQuery] = useState('');
  const [showCreateAccount, setShowCreateAccount] = useState(false);
  const [creatingAccount, setCreatingAccount] = useState(false);
  const [newAccount, setNewAccount] = useState<AdminCreateUserInput>({
    name: '', email: '', password: '', account_type: 'individual',
  });
  const [orders, setOrders] = useState<AdminOrderItem[]>([]);
  const [invitations, setInvitations] = useState<AdminInvitationItem[]>([]);
  const [leads, setLeads] = useState<AdminLeadsResponse | null>(null);
  const [auditLogs, setAuditLogs] = useState<AdminAuditLogItem[]>([]);
  const [contentRefreshToken, setContentRefreshToken] = useState(0);
  const [leadSearch, setLeadSearch] = useState('');
  const [leadType, setLeadType] = useState<'all' | 'business' | 'contact' | 'waitlist'>('all');

  const [adjustingUser, setAdjustingUser] = useState<AdminUserItem | null>(null);
  const [creditType, setCreditType] = useState<'image' | 'video'>('image');
  const [creditAmount, setCreditAmount] = useState('10');
  const [creditReason, setCreditReason] = useState('');

  const loadTab = async (activeTab: Tab, query = userQuery) => {
    if (activeTab === 'site-content') return;
    setLoading(true);
    setError(null);
    try {
      if (activeTab === 'overview') {
        setOverview(await adminApi.getOverview());
      } else if (activeTab === 'users') {
        const res = await adminApi.listUsers(query);
        setUsers(res.items);
      } else if (activeTab === 'orders') {
        const res = await adminApi.listOrders();
        setOrders(res.items);
      } else if (activeTab === 'invitations') {
        const res = await adminApi.listInvitations();
        setInvitations(res.items);
      } else if (activeTab === 'leads') {
        setLeads(await adminApi.listLeads(100));
      } else if (activeTab === 'audit') {
        const res = await adminApi.listAuditLogs();
        setAuditLogs(res.items);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load admin data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (authed) {
      loadTab(tab);
    }
  }, [tab, authed]);

  const handleAdminLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoginError(null);
    try {
      await adminApi.login(loginEmail, loginPassword);
      setAuthed(true);
    } catch (err) {
      setLoginError(err instanceof Error ? err.message : 'Invalid admin credentials');
    }
  };

  const handleLogout = () => {
    adminApi.logout();
    setAuthed(false);
  };

  const handleAdjustCredits = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!adjustingUser) return;
    const amt = parseInt(creditAmount, 10);
    if (!amt || !creditReason.trim()) return;
    try {
      const res = await adminApi.adjustCredits(adjustingUser.id, creditType, amt, creditReason.trim());
      setUsers((prev) =>
        prev.map((u) =>
          u.id === adjustingUser.id
            ? {
                ...u,
                imageCredits: res.creditType === 'image' ? res.credits : u.imageCredits,
                videoCredits: res.creditType === 'video' ? res.credits : u.videoCredits,
              }
            : u
        )
      );
      setAdjustingUser(null);
      setCreditReason('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to adjust credits');
    }
  };

  const handleImpersonate = async (u: AdminUserItem) => {
    try {
      const res = await adminApi.impersonateUser(u.id);
      const url = `/editor?impersonate_token=${encodeURIComponent(res.access_token)}`;
      window.open(url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to open user account');
    }
  };

  const handleToggleAdmin = async (u: AdminUserItem) => {
    try {
      const res = await adminApi.setAdminRole(u.id, !u.isAdmin);
      setUsers((prev) => prev.map((item) => (item.id === u.id ? { ...item, isAdmin: res.isAdmin } : item)));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update admin role');
    }
  };

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setCreatingAccount(true);
    try {
      const createdEmail = newAccount.email.trim();
      await adminApi.createUser(newAccount);
      setNewAccount({ name: '', email: '', password: '', account_type: 'individual' });
      setShowCreateAccount(false);
      setUserQuery(createdEmail);
      await loadTab('users', createdEmail);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create account');
    } finally {
      setCreatingAccount(false);
    }
  };

  const handleSetUserActive = async (user: AdminUserItem, isActive: boolean) => {
    if (user.isActive && !window.confirm(
      `Remove access for ${user.email}? They will no longer be able to sign in. Their invitations, credits, and payment history will be retained.`,
    )) return;

    setError(null);
    try {
      const result = await adminApi.setUserActive(user.id, isActive);
      setUsers((previous) => previous.map((item) =>
        item.id === user.id ? { ...item, isActive: result.isActive } : item,
      ));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update account access');
    }
  };

  const normalizedLeadSearch = leadSearch.trim().toLocaleLowerCase();
  const matchesLeadSearch = (...values: (string | null | undefined)[]) =>
    !normalizedLeadSearch || values.some((value) => value?.toLocaleLowerCase().includes(normalizedLeadSearch));
  const filteredEnquiries = (leads?.enquiries ?? []).filter(
    (item) => (leadType === 'all' || leadType === 'business') &&
      matchesLeadSearch(item.name, item.email, item.company, item.message),
  );
  const filteredContacts = (leads?.contacts ?? []).filter(
    (item) => (leadType === 'all' || leadType === 'contact') &&
      matchesLeadSearch(item.name, item.email, item.subject, item.message),
  );
  const filteredWaitlist = (leads?.waitlist ?? []).filter(
    (item) => (leadType === 'all' || leadType === 'waitlist') && matchesLeadSearch(item.email),
  );

  const downloadFilteredLeads = () => {
    const rows: string[][] = [
      ['Type', 'Name', 'Email', 'Company', 'Subject', 'Message', 'Created at'],
      ...filteredEnquiries.map((item) => [
        'Business enquiry', item.name, item.email, item.company ?? '', '', item.message, item.createdAt ?? '',
      ]),
      ...filteredContacts.map((item) => [
        'Contact', item.name, item.email, '', item.subject ?? '', item.message, item.createdAt ?? '',
      ]),
      ...filteredWaitlist.map((item) => [
        'Waitlist', '', item.email, '', '', '', item.createdAt ?? '',
      ]),
    ];
    const csv = rows.map((row) => row.map((value) => {
      const safeValue = /^[\t\r\n ]*[=+\-@]/.test(value) ? `'${value}` : value;
      return `"${safeValue.replace(/"/g, '""')}"`;
    }).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `sky-invites-leads-${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  };

  const tabs: { id: Tab; label: string }[] = [
    { id: 'overview', label: 'Overview' },
    { id: 'users', label: 'Users' },
    { id: 'orders', label: 'Orders' },
    { id: 'invitations', label: 'Invitations' },
    { id: 'leads', label: 'Leads' },
    { id: 'audit', label: 'Audit Logs' },
    { id: 'site-content', label: 'Website Content' },
  ];

  if (!authed) {
    return (
      <div className="admin-shell min-h-screen bg-slate-950 text-slate-100 flex items-center justify-center p-6">
        <form
          onSubmit={handleAdminLogin}
          className="w-full max-w-sm p-6 rounded-lg bg-slate-900 border border-slate-800 space-y-4"
        >
          <h1 className="text-xl font-semibold">Sky Invites Admin Login</h1>
          {loginError && (
            <div className="p-2.5 rounded bg-red-950/60 border border-red-800 text-red-200 text-xs">
              {loginError}
            </div>
          )}
          <input
            type="email"
            value={loginEmail}
            onChange={(e) => setLoginEmail(e.target.value)}
            placeholder="Admin email"
            className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 text-sm"
            required
          />
          <input
            type="password"
            value={loginPassword}
            onChange={(e) => setLoginPassword(e.target.value)}
            placeholder="Admin password"
            className="w-full px-3 py-2 rounded bg-slate-950 border border-slate-800 text-sm"
            required
          />
          <button
            type="submit"
            className="w-full py-2 rounded bg-indigo-600 hover:bg-indigo-500 text-sm font-medium"
          >
            Sign in to Admin
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="admin-shell min-h-screen bg-slate-950 text-slate-100 p-6">
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-semibold">Sky Invites Admin</h1>
            <p className="text-sm text-slate-400">Dedicated admin session (separate from user accounts)</p>
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => tab === 'site-content' ? setContentRefreshToken((value) => value + 1) : loadTab(tab)}
              className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-sm"
            >
              Refresh
            </button>
            <button
              onClick={handleLogout}
              className="px-3 py-1.5 rounded bg-red-900/60 hover:bg-red-800/70 text-sm text-red-100"
            >
              Logout
            </button>
          </div>
        </div>

        <div className="flex gap-2 border-b border-slate-800 pb-2 overflow-x-auto">
          {tabs.map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`px-3 py-1.5 rounded text-sm font-medium ${
                tab === t.id ? 'bg-indigo-600 text-white' : 'text-slate-300 hover:bg-slate-800'
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>

        {error && (
          <div className="p-3 rounded bg-red-950/60 border border-red-800 text-red-200 text-sm">
            {error}
          </div>
        )}

        {loading && <div className="text-sm text-slate-400">Loading...</div>}

        {tab === 'overview' && overview && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard label="Total Users" value={overview.totalUsers} />
            <StatCard label="Invitations" value={overview.totalInvitations} />
            <StatCard label="Paid Revenue" value={`₹${(overview.paidRevenuePaise / 100).toFixed(2)}`} />
            <StatCard label="Leads (Total)" value={overview.leadsCount} />
            <StatCard label="Orders" value={overview.totalOrders} />
            <StatCard label="Credits Issued" value={overview.totalCreditsIssued} />
            <StatCard label="Waitlist" value={overview.waitlistCount} />
            <StatCard label="Enquiries + Contacts" value={overview.enquiryCount + overview.contactCount} />
          </div>
        )}

        {tab === 'users' && (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  loadTab('users', userQuery);
                }}
                className="flex min-w-[min(100%,20rem)] flex-1 gap-2"
              >
                <input
                  value={userQuery}
                  onChange={(e) => setUserQuery(e.target.value)}
                  placeholder="Search by email, name, or ID..."
                  className="flex-1 px-3 py-2 rounded bg-slate-900 border border-slate-800 text-sm"
                />
                <button type="submit" className="px-4 py-2 rounded bg-indigo-600 text-sm font-medium">
                  Search
                </button>
              </form>
              <button
                type="button"
                onClick={() => setShowCreateAccount((open) => !open)}
                className="rounded bg-emerald-700 px-4 py-2 text-sm font-medium hover:bg-emerald-600"
              >
                {showCreateAccount ? 'Cancel' : 'Add account'}
              </button>
            </div>

            {showCreateAccount && (
              <form onSubmit={handleCreateAccount} className="grid gap-3 rounded border border-slate-800 bg-slate-900 p-4 sm:grid-cols-2">
                <input
                  required
                  maxLength={255}
                  value={newAccount.name}
                  onChange={(e) => setNewAccount((account) => ({ ...account, name: e.target.value }))}
                  placeholder="Customer name"
                  aria-label="Customer name"
                  className="rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
                <input
                  required
                  type="email"
                  maxLength={255}
                  value={newAccount.email}
                  onChange={(e) => setNewAccount((account) => ({ ...account, email: e.target.value }))}
                  placeholder="Email address"
                  aria-label="Email address"
                  className="rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
                <input
                  required
                  type="password"
                  minLength={8}
                  maxLength={128}
                  value={newAccount.password}
                  onChange={(e) => setNewAccount((account) => ({ ...account, password: e.target.value }))}
                  placeholder="Temporary password (8–128 characters)"
                  aria-label="Temporary password"
                  className="rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                />
                <select
                  value={newAccount.account_type}
                  onChange={(e) => setNewAccount((account) => ({ ...account, account_type: e.target.value as AdminCreateUserInput['account_type'] }))}
                  aria-label="Account type"
                  className="rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
                >
                  <option value="individual">Individual account</option>
                  <option value="business">Business account</option>
                </select>
                <p className="text-xs text-slate-400 sm:col-span-2">
                  The new account receives the standard free image credits. Share the temporary password with the customer directly.
                </p>
                <button
                  type="submit"
                  disabled={creatingAccount}
                  className="rounded bg-emerald-700 px-4 py-2 text-sm font-medium hover:bg-emerald-600 disabled:opacity-50 sm:col-span-2"
                >
                  {creatingAccount ? 'Creating…' : 'Create account'}
                </button>
              </form>
            )}

            {adjustingUser && (
              <form
                onSubmit={handleAdjustCredits}
                className="p-4 rounded bg-slate-900 border border-slate-700 flex flex-wrap gap-3 items-end"
              >
                <div className="text-sm font-medium w-full">
                  Adjust credits for {adjustingUser.email} (Image: {adjustingUser.imageCredits} | Video: {adjustingUser.videoCredits})
                </div>
                <select
                  value={creditType}
                  onChange={(e) => setCreditType(e.target.value as 'image' | 'video')}
                  className="px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-sm"
                >
                  <option value="image">Image Credits</option>
                  <option value="video">Video Credits</option>
                </select>
                <input
                  type="number"
                  value={creditAmount}
                  onChange={(e) => setCreditAmount(e.target.value)}
                  className="w-28 px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-sm"
                  placeholder="Amount"
                />
                <input
                  value={creditReason}
                  onChange={(e) => setCreditReason(e.target.value)}
                  className="flex-1 min-w-[200px] px-2 py-1.5 rounded bg-slate-950 border border-slate-700 text-sm"
                  placeholder="Reason (required for audit log)"
                  required
                />
                <button type="submit" className="px-3 py-1.5 rounded bg-emerald-600 text-sm">
                  Apply
                </button>
                <button
                  type="button"
                  onClick={() => setAdjustingUser(null)}
                  className="px-3 py-1.5 rounded bg-slate-800 text-sm"
                >
                  Cancel
                </button>
              </form>
            )}

            <div className="overflow-x-auto border border-slate-800 rounded">
              <table className="w-full text-sm text-left">
                <thead className="bg-slate-900 text-slate-400">
                  <tr>
                    <th className="p-3">Email</th>
                    <th className="p-3">Name</th>
                    <th className="p-3">Image</th>
                    <th className="p-3">Video</th>
                    <th className="p-3">Role</th>
                    <th className="p-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="p-3">{u.email}</td>
                      <td className="p-3">{u.name}</td>
                      <td className="p-3 font-mono">{u.imageCredits}</td>
                      <td className="p-3 font-mono">{u.videoCredits}</td>
                      <td className="p-3">{u.isActive ? (u.isAdmin ? 'Admin' : 'User') : 'Inactive account'}</td>
                      <td className="p-3 flex gap-2">
                        <button
                          onClick={() => handleImpersonate(u)}
                          disabled={!u.isActive}
                          className="px-2 py-1 rounded bg-indigo-700 hover:bg-indigo-600 text-xs"
                        >
                          Open as User
                        </button>
                        <button
                          onClick={() => setAdjustingUser(u)}
                          className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs"
                        >
                          Adjust Credits
                        </button>
                        <button
                          onClick={() => handleToggleAdmin(u)}
                          className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-xs"
                        >
                          {u.isAdmin ? 'Revoke Admin' : 'Make Admin'}
                        </button>
                        <button
                          onClick={() => handleSetUserActive(u, !u.isActive)}
                          className={`px-2 py-1 rounded text-xs ${u.isActive ? 'bg-red-900/70 hover:bg-red-800' : 'bg-emerald-800 hover:bg-emerald-700'}`}
                        >
                          {u.isActive ? 'Remove account' : 'Restore account'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {tab === 'orders' && (
          <div className="overflow-x-auto border border-slate-800 rounded">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-900 text-slate-400">
                <tr>
                  <th className="p-3">Order ID</th>
                  <th className="p-3">User ID</th>
                  <th className="p-3">Pack</th>
                  <th className="p-3">Amount</th>
                  <th className="p-3">Credits</th>
                  <th className="p-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {orders.map((o) => (
                  <tr key={o.id}>
                    <td className="p-3 font-mono text-xs">{o.id}</td>
                    <td className="p-3 font-mono text-xs">{o.userId}</td>
                    <td className="p-3">{o.packId}</td>
                    <td className="p-3">₹{(o.amountPaise / 100).toFixed(2)}</td>
                    <td className="p-3">{o.credits}</td>
                    <td className="p-3">{o.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'invitations' && (
          <div className="overflow-x-auto border border-slate-800 rounded">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-900 text-slate-400">
                <tr>
                  <th className="p-3">ID</th>
                  <th className="p-3">User ID</th>
                  <th className="p-3">Type</th>
                  <th className="p-3">Status</th>
                  <th className="p-3">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {invitations.map((inv) => (
                  <tr key={inv.id}>
                    <td className="p-3 font-mono text-xs">{inv.id}</td>
                    <td className="p-3 font-mono text-xs">{inv.userId || '-'}</td>
                    <td className="p-3">{inv.type || '-'}</td>
                    <td className="p-3">{inv.status || '-'}</td>
                    <td className="p-3 text-xs text-slate-400">{inv.createdAt || '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'leads' && leads && (
          <div className="space-y-6">
            <div className="flex flex-col gap-3 rounded border border-slate-800 bg-slate-900 p-4 sm:flex-row">
              <input
                type="search"
                value={leadSearch}
                onChange={(e) => setLeadSearch(e.target.value)}
                placeholder="Search name, email, company, subject, or message"
                aria-label="Search leads"
                className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
              />
              <select
                value={leadType}
                onChange={(e) => setLeadType(e.target.value as typeof leadType)}
                aria-label="Filter leads by type"
                className="rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm"
              >
                <option value="all">All lead types</option>
                <option value="business">Business enquiries</option>
                <option value="contact">Contact messages</option>
                <option value="waitlist">Waitlist</option>
              </select>
              <button
                type="button"
                onClick={downloadFilteredLeads}
                disabled={filteredEnquiries.length + filteredContacts.length + filteredWaitlist.length === 0}
                className="rounded bg-indigo-600 px-4 py-2 text-sm font-medium hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Download CSV
              </button>
            </div>
            <div>
              <h2 className="text-lg font-medium mb-2">Business Enquiries ({filteredEnquiries.length})</h2>
              <div className="space-y-2">
                {filteredEnquiries.map((e) => (
                  <div key={e.id} className="p-3 rounded bg-slate-900 border border-slate-800 text-sm">
                    <div className="font-medium">{e.name} ({e.email}) {e.company ? `— ${e.company}` : ''}</div>
                    <div className="text-slate-300 mt-1">{e.message}</div>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <h2 className="text-lg font-medium mb-2">Contact Messages ({filteredContacts.length})</h2>
              <div className="space-y-2">
                {filteredContacts.map((c) => (
                  <div key={c.id} className="p-3 rounded bg-slate-900 border border-slate-800 text-sm">
                    <div className="font-medium">{c.name} ({c.email}) {c.subject ? `— ${c.subject}` : ''}</div>
                    <div className="text-slate-300 mt-1">{c.message}</div>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <h2 className="text-lg font-medium mb-2">Waitlist ({filteredWaitlist.length})</h2>
              <div className="flex flex-wrap gap-2">
                {filteredWaitlist.map((w) => (
                  <span key={w.id} className="px-2.5 py-1 rounded bg-slate-900 border border-slate-800 text-xs">
                    {w.email}
                  </span>
                ))}
              </div>
            </div>
            {filteredEnquiries.length + filteredContacts.length + filteredWaitlist.length === 0 && (
              <p className="rounded border border-slate-800 bg-slate-900 p-4 text-sm text-slate-400">
                No leads match these filters.
              </p>
            )}
          </div>
        )}

        {tab === 'audit' && (
          <div className="overflow-x-auto border border-slate-800 rounded">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-900 text-slate-400">
                <tr>
                  <th className="p-3">Time</th>
                  <th className="p-3">Admin</th>
                  <th className="p-3">Action</th>
                  <th className="p-3">Target</th>
                  <th className="p-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="p-3 text-xs text-slate-400">{log.createdAt || '-'}</td>
                    <td className="p-3 font-mono text-xs">{log.adminId || '-'}</td>
                    <td className="p-3">{log.action}</td>
                    <td className="p-3 text-xs">{log.targetType}: {log.targetId || '-'}</td>
                    <td className="p-3 font-mono text-xs">{log.details ? JSON.stringify(log.details) : '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'site-content' && <AdminSiteContentTab refreshToken={contentRefreshToken} />}
      </div>
    </div>
  );
};

const StatCard: React.FC<{ label: string; value: string | number }> = ({ label, value }) => (
  <div className="p-4 rounded bg-slate-900 border border-slate-800">
    <div className="text-xs text-slate-400">{label}</div>
    <div className="text-xl font-semibold mt-1">{value}</div>
  </div>
);
