import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { AlertTriangle, Undo2 } from "lucide-react";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription,
} from "@/components/ui/dialog";

export default function RestoreMissingBanner({ onRestored }) {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = () => api.get("/products/missing-linked").then(({ data }) => setItems(data.items || [])).catch(() => setItems([]));
  useEffect(() => { load(); }, []);

  if (!items.length) return null;

  const restore = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/products/restore-missing", { item_ids: items.map((x) => x.item_id) });
      toast.success(`Restored ${data.restored.length} item(s) to Product Master`);
      setOpen(false);
      await load();
      onRestored();
    } catch (e) {
      toast.error(e?.response?.data?.detail || "Could not restore");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-sm border border-amber-300 bg-amber-50 p-3 flex flex-wrap items-center gap-3" data-testid="restore-missing-banner">
      <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0" />
      <div className="flex-1 min-w-[200px] text-sm text-amber-900">
        <b>{items.length} deleted item(s)</b> are still used on dispatch slips / orders.
      </div>
      <Button size="sm" variant="outline" className="rounded-sm border-amber-400" onClick={() => setOpen(true)} data-testid="restore-missing-review-btn">
        <Undo2 className="w-4 h-4 mr-1" /> Review & restore
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="rounded-sm max-w-lg" data-testid="restore-missing-dialog">
          <DialogHeader>
            <DialogTitle className="font-heading">Bring these items back to Product Master?</DialogTitle>
            <DialogDescription>Nothing changes until you press “Yes, restore”. Each item comes back with the same name under its product. If an item with the same name already exists, the old slips/orders are linked to that item instead (no duplicate).</DialogDescription>
          </DialogHeader>
          <div className="max-h-[50vh] overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-sm">
            {items.map((x) => (
              <div key={x.item_id} className="px-2 py-2 text-sm" data-testid={`restore-missing-item-${x.item_id}`}>
                <div className="font-bold text-slate-900">{x.item_name}</div>
                <div className="text-[11px] text-slate-500">
                  {x.product_name || "No product"} · {x.slips.length ? `slips #${x.slips.slice(0, 8).join(", #")}` : ""}
                  {x.orders ? ` · ${x.orders} order(s)` : ""}
                </div>
              </div>
            ))}
          </div>
          <DialogFooter>
            <Button variant="outline" className="rounded-sm" onClick={() => setOpen(false)} data-testid="restore-missing-cancel-btn">No, leave it</Button>
            <Button className="rounded-sm bg-[#E65100] hover:bg-[#CC4800] text-white" disabled={busy} onClick={restore} data-testid="restore-missing-confirm-btn">
              {busy ? "Restoring…" : "Yes, restore"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
