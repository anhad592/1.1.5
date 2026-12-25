import React, { useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Barcode, Search, X } from "lucide-react";

function PartyRow({ p, onOpenSlip }) {
  return (
    <div className="px-3 py-2" data-testid={`code-usage-party-${p.customer_id || p.party}`}>
      <div className="flex items-baseline justify-between gap-2">
        <span className="font-bold text-slate-900 text-sm">{p.party}</span>
        <span className="font-mono-num text-xs text-slate-600 shrink-0">{p.total_qty} pcs · {p.slips.length} slip(s)</span>
      </div>
      <div className="mt-1 flex flex-wrap gap-1">
        {p.slips.map((s) => (
          <button key={s.slip_no} type="button" onClick={() => onOpenSlip(s.slip_no)}
                  className="text-[11px] font-mono-num px-1.5 py-0.5 rounded-sm border border-orange-200 bg-orange-50 text-[#E65100] hover:bg-orange-100"
                  data-testid={`code-usage-slip-${s.slip_no}`}>
            #{s.slip_no} · {s.quantity} · {s.date}
          </button>
        ))}
      </div>
    </div>
  );
}

export default function CodeUsageSearch({ onOpenSlip }) {
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);

  const find = async () => {
    if (!code.trim()) return;
    setBusy(true);
    try {
      const { data } = await api.get(`/items/by-code/${encodeURIComponent(code.trim())}/usage`);
      setRes(data);
    } catch (e) {
      setRes(null);
      toast.error(e?.response?.data?.detail || "Search failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="bg-white border border-slate-200 rounded-sm p-3" data-testid="code-usage-search">
      <div className="flex items-center gap-3 flex-wrap">
        <div className="flex items-center gap-2">
          <Barcode className="w-4 h-4 text-[#E65100]" />
          <span className="text-[10px] uppercase tracking-[0.15em] font-bold text-slate-700 whitespace-nowrap">Find by product code</span>
        </div>
        <div className="relative flex-1 min-w-[180px] max-w-sm">
          <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" />
          <Input value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
                 onKeyDown={(e) => { if (e.key === "Enter") find(); }}
                 placeholder="e.g. JKSS22" data-testid="code-usage-input"
                 className="h-9 pl-8 rounded-sm font-mono-num" />
        </div>
        <Button type="button" onClick={find} disabled={busy || !code.trim()} data-testid="code-usage-btn"
                className="bg-[#E65100] hover:bg-[#CC4800] text-white rounded-sm h-9 font-bold disabled:opacity-50">
          {busy ? "Searching…" : "Find parties"}
        </Button>
      </div>
      {res && (
        <div className="mt-3 border border-slate-200 rounded-sm" data-testid="code-usage-result">
          <div className="px-3 py-2 bg-slate-50 border-b border-slate-200 flex items-center justify-between gap-2">
            <div className="text-sm">
              <span className="font-mono-num font-bold text-green-800 mr-1.5">[{res.item.product_code}]</span>
              <span className="font-bold text-slate-900">{res.item.name}</span>
              <span className="text-xs text-slate-500 ml-2" data-testid="code-usage-summary">
                {res.parties.length} part{res.parties.length === 1 ? "y" : "ies"} · {res.slip_count} slip(s)
              </span>
            </div>
            <button type="button" onClick={() => setRes(null)} className="text-slate-400 hover:text-slate-700" data-testid="code-usage-close">
              <X className="w-4 h-4" />
            </button>
          </div>
          <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
            {res.parties.length === 0 && <div className="px-3 py-2 text-sm text-slate-500">Not dispatched to any party yet.</div>}
            {res.parties.map((p) => <PartyRow key={p.customer_id || p.party} p={p} onOpenSlip={onOpenSlip} />)}
          </div>
          {res.open_orders.length > 0 && (
            <div className="border-t border-slate-200 px-3 py-2" data-testid="code-usage-open-orders">
              <div className="text-[10px] uppercase tracking-wider font-bold text-slate-500 mb-1">Open orders ({res.open_orders.length})</div>
              {res.open_orders.map((o) => (
                <div key={o.order_id} className="text-xs text-slate-700 flex justify-between gap-2">
                  <span>{o.party}</span><span className="font-mono-num">{o.quantity} pcs · {o.status} · {o.date}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
