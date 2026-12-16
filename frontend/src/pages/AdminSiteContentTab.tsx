import React, { useEffect, useState } from 'react';
import {
  adminApi,
  AdminSiteExample,
  AdminSiteTestimonial,
  SiteExampleInput,
  SiteTestimonialInput,
} from '../services/adminApi';
import { CATEGORY_LIST } from '../site/mock/data';

const emptyExample: SiteExampleInput = {
  title: '', category: 'Wedding', caption: '', youtube_url: '', sort_order: 0, is_published: true,
};
const emptyTestimonial: SiteTestimonialInput = {
  client_name: '', event_label: '', quote: '', screenshot_url: '', sort_order: 0, is_published: true,
};
const API_BASE = (import.meta.env.VITE_API_URL || '').replace(/\/$/, '');
const assetUrl = (url: string) => url.startsWith('/') ? `${API_BASE}${url}` : url;

export const AdminSiteContentTab: React.FC<{ refreshToken?: number }> = ({ refreshToken = 0 }) => {
  const [section, setSection] = useState<'examples' | 'testimonials'>('examples');
  const [examples, setExamples] = useState<AdminSiteExample[]>([]);
  const [testimonials, setTestimonials] = useState<AdminSiteTestimonial[]>([]);
  const [example, setExample] = useState<SiteExampleInput>(emptyExample);
  const [testimonial, setTestimonial] = useState<SiteTestimonialInput>(emptyTestimonial);
  const [editingExample, setEditingExample] = useState<string | null>(null);
  const [editingTestimonial, setEditingTestimonial] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const content = await adminApi.listSiteContent();
      setExamples(content.examples);
      setTestimonials(content.testimonials);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load website content.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { void load(); }, [refreshToken]);

  const saveExample = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (editingExample) await adminApi.updateSiteExample(editingExample, example);
      else await adminApi.createSiteExample(example);
      setExample(emptyExample);
      setEditingExample(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save invitation.');
    } finally {
      setSaving(false);
    }
  };

  const editExample = (item: AdminSiteExample) => {
    setEditingExample(item.id);
    setExample({
      title: item.title, category: item.category, caption: item.caption,
      youtube_url: item.youtubeUrl, sort_order: item.sortOrder, is_published: item.isPublished,
    });
  };

  const saveTestimonial = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (editingTestimonial) await adminApi.updateSiteTestimonial(editingTestimonial, testimonial);
      else await adminApi.createSiteTestimonial(testimonial);
      setTestimonial(emptyTestimonial);
      setEditingTestimonial(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save testimonial.');
    } finally {
      setSaving(false);
    }
  };

  const editTestimonial = (item: AdminSiteTestimonial) => {
    setEditingTestimonial(item.id);
    setTestimonial({
      client_name: item.clientName, event_label: item.eventLabel, quote: item.quote,
      screenshot_url: item.screenshotUrl, sort_order: item.sortOrder, is_published: item.isPublished,
    });
  };

  const uploadScreenshot = async (file?: File) => {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const result = await adminApi.uploadTestimonialImage(file);
      setTestimonial((current) => ({ ...current, screenshot_url: result.url }));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not upload screenshot.');
    } finally {
      setUploading(false);
    }
  };

  const removeExample = async (item: AdminSiteExample) => {
    if (!window.confirm(`Delete “${item.title}” from the website gallery?`)) return;
    try { await adminApi.deleteSiteExample(item.id); await load(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not delete invitation.'); }
  };
  const removeTestimonial = async (item: AdminSiteTestimonial) => {
    if (!window.confirm(`Delete the testimonial from ${item.clientName}?`)) return;
    try { await adminApi.deleteSiteTestimonial(item.id); await load(); }
    catch (err) { setError(err instanceof Error ? err.message : 'Could not delete testimonial.'); }
  };

  const fieldClass = 'w-full rounded border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100';
  const labelClass = 'block space-y-1.5 text-xs text-slate-300';
  const buttonClass = 'rounded px-3 py-1.5 text-xs font-medium';

  return (
    <section className="space-y-5">
      <div>
        <h2 className="text-xl font-semibold">Website content</h2>
        <p className="mt-1 text-sm text-slate-400">Manage invitation videos and client testimonials shown on the home page.</p>
      </div>

      <div className="flex gap-2 border-b border-slate-800 pb-2">
        <button type="button" onClick={() => setSection('examples')} className={`${buttonClass} ${section === 'examples' ? 'bg-indigo-600 text-white' : 'bg-slate-800 text-slate-300'}`}>
          Invitation gallery ({examples.length})
        </button>
        <button type="button" onClick={() => setSection('testimonials')} className={`${buttonClass} ${section === 'testimonials' ? 'bg-indigo-600 text-white' : 'bg-slate-800 text-slate-300'}`}>
          Testimonials ({testimonials.length})
        </button>
      </div>

      {error && <p role="alert" className="rounded border border-red-800 bg-red-950/60 p-3 text-sm text-red-200">{error}</p>}
      {loading && <p className="text-sm text-slate-400">Loading website content…</p>}

      {section === 'examples' && (
        <div className="grid gap-5 xl:grid-cols-2">
          <form onSubmit={saveExample} className="h-fit space-y-3 rounded border border-slate-800 bg-slate-900 p-4">
            <h3 className="font-medium">{editingExample ? 'Edit invitation' : 'Add invitation video'}</h3>
            <label className={labelClass}>Title<input className={fieldClass} required maxLength={180} value={example.title} onChange={(e) => setExample({ ...example, title: e.target.value })} /></label>
            <label className={labelClass}>Occasion<select className={fieldClass} value={example.category} onChange={(e) => setExample({ ...example, category: e.target.value })}>{CATEGORY_LIST.map((category) => <option key={category}>{category}</option>)}</select></label>
            <label className={labelClass}>YouTube link<input className={fieldClass} type="url" required placeholder="https://youtu.be/..." value={example.youtube_url} onChange={(e) => setExample({ ...example, youtube_url: e.target.value })} /></label>
            <label className={labelClass}>Short description<textarea className={fieldClass} rows={3} maxLength={1000} value={example.caption} onChange={(e) => setExample({ ...example, caption: e.target.value })} /></label>
            <div className="grid grid-cols-2 gap-3">
              <label className={labelClass}>Display order<input className={fieldClass} type="number" min="0" max="10000" value={example.sort_order} onChange={(e) => setExample({ ...example, sort_order: Number(e.target.value) })} /></label>
              <label className="flex items-center gap-2 pt-5 text-xs text-slate-300"><input type="checkbox" checked={example.is_published} onChange={(e) => setExample({ ...example, is_published: e.target.checked })} /> Published on site</label>
            </div>
            <div className="flex gap-2"><button disabled={saving} className={`${buttonClass} bg-indigo-600 text-white disabled:opacity-50`}>{saving ? 'Saving…' : editingExample ? 'Save changes' : 'Add to gallery'}</button>{editingExample && <button type="button" onClick={() => { setEditingExample(null); setExample(emptyExample); }} className={`${buttonClass} bg-slate-800`}>Cancel</button>}</div>
          </form>

          <div className="space-y-3">
            {examples.map((item) => <article key={item.id} className="flex gap-3 rounded border border-slate-800 bg-slate-900 p-3">
              <img src={item.posterImage} alt="" className="h-28 w-16 rounded object-cover" />
              <div className="min-w-0 flex-1"><div className="font-medium">{item.title}</div><div className="text-xs text-slate-400">{item.category} · Order {item.sortOrder} · {item.isPublished ? 'Published' : 'Hidden'}</div><p className="mt-1 line-clamp-2 text-xs text-slate-300">{item.caption}</p><div className="mt-3 flex gap-2"><button type="button" onClick={() => editExample(item)} className={`${buttonClass} bg-slate-800`}>Edit</button><button type="button" onClick={() => void removeExample(item)} className={`${buttonClass} bg-red-950 text-red-200`}>Delete</button></div></div>
            </article>)}
            {!loading && examples.length === 0 && <p className="rounded border border-slate-800 p-4 text-sm text-slate-400">No invitation videos yet. Add one with its YouTube link.</p>}
          </div>
        </div>
      )}

      {section === 'testimonials' && (
        <div className="grid gap-5 xl:grid-cols-2">
          <form onSubmit={saveTestimonial} className="h-fit space-y-3 rounded border border-slate-800 bg-slate-900 p-4">
            <h3 className="font-medium">{editingTestimonial ? 'Edit testimonial' : 'Add client testimonial'}</h3>
            <label className={labelClass}>Client name<input className={fieldClass} required maxLength={120} value={testimonial.client_name} onChange={(e) => setTestimonial({ ...testimonial, client_name: e.target.value })} /></label>
            <label className={labelClass}>Celebration / event<input className={fieldClass} maxLength={120} placeholder="Wedding invitation" value={testimonial.event_label} onChange={(e) => setTestimonial({ ...testimonial, event_label: e.target.value })} /></label>
            <label className={labelClass}>Client message<textarea className={fieldClass} rows={4} maxLength={2000} placeholder="Paste the client's message here" value={testimonial.quote} onChange={(e) => setTestimonial({ ...testimonial, quote: e.target.value })} /></label>
            <label className={labelClass}>WhatsApp screenshot (PNG, JPEG, or WebP; max 5 MB)<input className={fieldClass} type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => void uploadScreenshot(e.target.files?.[0])} /></label>
            {testimonial.screenshot_url && <div className="flex items-start gap-3"><img src={assetUrl(testimonial.screenshot_url)} alt="Testimonial screenshot preview" className="max-h-48 max-w-40 rounded border border-slate-700 object-contain" /><button type="button" onClick={() => setTestimonial({ ...testimonial, screenshot_url: '' })} className={`${buttonClass} bg-slate-800`}>Remove screenshot</button></div>}
            {uploading && <p className="text-xs text-slate-400">Uploading screenshot…</p>}
            <div className="grid grid-cols-2 gap-3">
              <label className={labelClass}>Display order<input className={fieldClass} type="number" min="0" max="10000" value={testimonial.sort_order} onChange={(e) => setTestimonial({ ...testimonial, sort_order: Number(e.target.value) })} /></label>
              <label className="flex items-center gap-2 pt-5 text-xs text-slate-300"><input type="checkbox" checked={testimonial.is_published} onChange={(e) => setTestimonial({ ...testimonial, is_published: e.target.checked })} /> Published on site</label>
            </div>
            <p className="text-xs text-slate-500">Add a message, a screenshot, or both. Get the client's permission before publishing their name or chat screenshot.</p>
            <div className="flex gap-2"><button disabled={saving || uploading} className={`${buttonClass} bg-indigo-600 text-white disabled:opacity-50`}>{saving ? 'Saving…' : editingTestimonial ? 'Save changes' : 'Add testimonial'}</button>{editingTestimonial && <button type="button" onClick={() => { setEditingTestimonial(null); setTestimonial(emptyTestimonial); }} className={`${buttonClass} bg-slate-800`}>Cancel</button>}</div>
          </form>

          <div className="space-y-3">
            {testimonials.map((item) => <article key={item.id} className="rounded border border-slate-800 bg-slate-900 p-4">
              <div className="flex justify-between gap-3"><div><div className="font-medium">{item.clientName}</div><div className="text-xs text-slate-400">{item.eventLabel || 'Client'} · Order {item.sortOrder} · {item.isPublished ? 'Published' : 'Hidden'}</div></div>{item.screenshotUrl && <img src={assetUrl(item.screenshotUrl)} alt="" className="h-20 max-w-24 rounded object-cover" />}</div>
              {item.quote && <p className="mt-2 whitespace-pre-wrap text-sm text-slate-300">{item.quote}</p>}
              <div className="mt-3 flex gap-2"><button type="button" onClick={() => editTestimonial(item)} className={`${buttonClass} bg-slate-800`}>Edit</button><button type="button" onClick={() => void removeTestimonial(item)} className={`${buttonClass} bg-red-950 text-red-200`}>Delete</button></div>
            </article>)}
            {!loading && testimonials.length === 0 && <p className="rounded border border-slate-800 p-4 text-sm text-slate-400">No testimonials yet. Add client text or a WhatsApp screenshot.</p>}
          </div>
        </div>
      )}
    </section>
  );
};
