import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { BellRing, Send, Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import DispatchEditDialog from "@/components/DispatchEditDialog";

export default function PendingAlertCard() {
  const [data, setData] = useState(null);
  const [sending, setSending] = useState(false);
  const [editing, setEditing] = useState(null); // { dispatch, customer }
  const [opening, setOpening] = useState(null);

  const openSlip = async (slipNo) => {
    setOpening(slipNo);
    try {
      const { data: r } = await api.get(`/dispatches/by-slip/${slipNo}`);
      setEditing({ dispatch: r.dispatch, customer: r.customer || {} });
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Could not open slip");
    } finally { setOpening(null); }
  };

  const load = () => api.get("/admin/pending-alert/preview").then((r) => setData(r.data)).catch(() => setData(null));
  useEffect(() => { load(); }, []);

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

  const items = data?.items || [];
  return (
    <div className="bg-white border border-slate-200 rounded-sm p-5 max-w-3xl" data-testid="pending-alert-card">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="font-heading font-extrabold text-slate-900 inline-flex items-center gap-2">
            <BellRing className="w-4 h-4 text-red-700" /> Daily Pending Alert
          </div>
          <p className="text-xs text-slate-500 mt-1">
            Every evening at <b>{data?.schedule || "20:00 IST"}</b> an email goes to <b>{data?.send_to || "the backup email"}</b> listing
            slips from the last 7 days still missing GR number or bags.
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
      <div className="mt-4 border-t border-slate-100 pt-3" data-testid="pending-alert-list">
        <div className="text-[10px] uppercase tracking-[0.15em] font-bold text-slate-500 mb-2">
          Pending right now · {items.length}{items.length > 0 && " · tap a slip to fill it in"}
        </div>
        {items.length === 0 ? (
          <div className="text-sm text-emerald-700 font-semibold">All slips complete</div>
        ) : (
          <div className="max-h-64 overflow-y-auto divide-y divide-slate-100">
            {items.map((i) => (
              <button type="button" key={i.slip_no} onClick={() => openSlip(i.slip_no)} disabled={opening === i.slip_no}
                      className="w-full text-left py-2 px-1 flex items-center gap-3 text-sm hover:bg-red-50 transition-colors rounded-sm disabled:opacity-60"
                      title="Tap to fill GR number and bags"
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
