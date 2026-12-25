import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { BellRing, Send, Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import DispatchEditDialog from "@/components/DispatchEditDialog";

// Filter chips: show only slips missing one kind of detail.
const PENDING_FILTERS = [
  { key: "all", label: "All", match: () => true },
  { key: "gr", label: "GR#", match: (m) => m.includes("GR#") },
  { key: "bags", label: "Bags", match: (m) => m.includes("bags") },
  { key: "mark", label: "Pvt mark / Bill no.", match: (m) => m.includes("pvt mark") || m.includes("bill no.") },
  { key: "bill", label: "Bill amt", match: (m) => m.includes("bill amt") },
];

export default function PendingAlertCard({ listOnly = false }) {
  const [data, setData] = useState(null);
  const [sending, setSending] = useState(false);
  const [editing, setEditing] = useState(null); // { dispatch, customer }
  const [opening, setOpening] = useState(null);
  const [filter, setFilter] = useState("all");

  const openSlip = async (slipNo) => {
    setOpening(slipNo);
    try {
      const { data: r } = await api.get(`/dispatches/by-slip/${slipNo}`);
      setEditing({ dispatch: r.dispatch, customer: r.customer || {} });
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Could not open slip");
    } finally { setOpening(null); }
  };

  // listOnly = the staff-visible Pending Slips page (no email controls, no admin endpoint).
  const load = () => api.get(listOnly ? "/pending-slips" : "/admin/pending-alert/preview").then((r) => setData(r.data)).catch(() => setData(null));
  useEffect(() => { load(); }, []);
  // Opened from the "pending slips" notification → bring this card into view.
  useEffect(() => {
    if (window.location.hash === "#pending-alert") {
      setTimeout(() => document.getElementById("pending-alert")?.scrollIntoView({ behavior: "smooth", block: "start" }), 300);
    }
  }, []);

  const send = async () => {
    setSending(true);
    try {
      const { data: r } = await api.post("/admin/pending-alert/send");
      toast.success(`Pending alert sent to ${r.sent_to} (${r.count} slips)`);
      load();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Could not send alert");
    } finally { setSending(false); }
  };

  const allItems = data?.items || [];
  const counts = Object.fromEntries(PENDING_FILTERS.map((f) => [f.key, allItems.filter((i) => f.match(i.missing || [])).length]));
  const active = PENDING_FILTERS.find((f) => f.key === filter) || PENDING_FILTERS[0];
  const items = allItems.filter((i) => active.match(i.missing || []));
  return (
    <div id="pending-alert" className="bg-white border border-slate-200 rounded-sm p-5 max-w-3xl scroll-mt-20" data-testid="pending-alert-card">
      {listOnly ? (
        <div className="font-heading font-extrabold text-slate-900 inline-flex items-center gap-2" data-testid="pending-slips-title">
          <BellRing className="w-4 h-4 text-red-700" /> Pending Slips
          <span className="text-xs font-normal text-slate-500">— slips still missing GR number, bags, pvt mark / bill number or bill amount</span>
        </div>
      ) : (
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="font-heading font-extrabold text-slate-900 inline-flex items-center gap-2">
            <BellRing className="w-4 h-4 text-red-700" /> Daily Pending Alert
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Every evening at <b>{data?.schedule || "20:00 IST"}</b> an email goes to <b>{data?.send_to || "the backup email"}</b> listing
            every pending (red) slip of any date — missing GR number, bags, pvt mark / bill number or bill amount.
          </p>
          {data?.last_run_at && (
            <p className="text-[11px] text-slate-400 mt-1" data-testid="pending-alert-last-run">
              Last sent {new Date(data.last_run_at).toLocaleString("en-IN")} · {data.last_count} slips
            </p>
          )}
        </div>
        <Button onClick={send} disabled={sending} data-testid="pending-alert-send-btn"
                className="rounded-sm min-h-9 h-auto py-2 font-bold bg-red-700 hover:bg-red-800 text-white">
          <Send className="w-4 h-4 mr-1.5" /> {sending ? "Sending…" : "Send now"}
        </Button>
      </div>
      )}
      <div className="mt-4 border-t border-slate-100 pt-3" data-testid="pending-alert-list">
        <div className="flex flex-wrap gap-1.5 mb-3" data-testid="pending-alert-filters">
          {PENDING_FILTERS.map((f) => {
            const on = filter === f.key;
            return (
              <button type="button" key={f.key} onClick={() => setFilter(f.key)}
                      className={`h-8 px-3 rounded-sm border text-xs font-bold transition-colors ${on ? "bg-red-700 border-red-700 text-white" : "bg-white border-slate-300 text-slate-700 hover:bg-red-50"}`}
                      aria-pressed={on}
                      data-testid={`pending-alert-filter-${f.key}`}>
                {f.label} <span className={on ? "text-white/80" : "text-slate-400"}>· {counts[f.key] || 0}</span>
              </button>
            );
          })}
        </div>
        <div className="text-[10px] uppercase tracking-[0.15em] font-bold text-slate-500 mb-2">
          Pending right now · {items.length}{items.length > 0 && " · tap a slip to fill it in"}
        </div>
        {items.length === 0 ? (
          <div className="text-sm text-emerald-700 font-semibold" data-testid="pending-alert-empty">{filter === "all" ? "All slips complete" : `No slips missing ${active.label}`}</div>
        ) : (
          <div className={`${listOnly ? "" : "max-h-64 overflow-y-auto"} divide-y divide-slate-100`}>
            {items.map((i) => (
              <button type="button" key={i.slip_no} onClick={() => openSlip(i.slip_no)} disabled={opening === i.slip_no}
                      className="w-full text-left py-2 px-1 flex items-center gap-3 text-sm hover:bg-red-50 transition-colors rounded-sm disabled:opacity-60"
                      title="Tap to fill the missing details"
                      data-testid={`pending-alert-row-${i.slip_no}`}>
                <span className="font-mono-num font-bold w-14 shrink-0">#{i.slip_no}</span>
                <span className="flex-1 min-w-0">
                  <span className="block font-semibold text-slate-800 leading-snug break-words" data-testid={`pending-alert-party-${i.slip_no}`}>{i.party}</span>
                  <span className="block text-[11px] text-slate-500">{i.date}</span>
                </span>
                <span className="text-xs font-bold text-red-700 shrink-0">{opening === i.slip_no ? "Opening…" : i.missing.join(", ")}</span>
                <Pencil className="w-3.5 h-3.5 text-slate-400 shrink-0" />
              </button>
            ))}
          </div>
        )}
      </div>
      <DispatchEditDialog
        open={!!editing}
        onOpenChange={(o) => { if (!o) setEditing(null); }}
        dispatch={editing?.dispatch}
        customerCity={editing?.customer?.city || editing?.dispatch?.customer_city || ""}
        customerLocation={editing?.customer?.location || ""}
        customerAddress={editing?.customer?.address || ""}
        focusGr
        onSaved={() => { setEditing(null); load(); }}
      />
    </div>
  );
}
