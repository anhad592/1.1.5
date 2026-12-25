import React from "react";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription,
} from "@/components/ui/dialog";

function Section({ title, count, children, testid }) {
  if (!count) return null;
  return (
    <div data-testid={testid}>
      <div className="text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">{title} ({count})</div>
      <div className="max-h-48 overflow-y-auto rounded-sm border border-slate-200 divide-y divide-slate-100 bg-white">{children}</div>
    </div>
  );
}

export default function ProductLinksDialog({ data, onClose }) {
  const open = !!data;
  const d = data || {};
  const name = d.product?.name || d.item?.name;
  const skus = d.skus || [];
  const disp = d.dispatches || [];
  const orders = d.orders || [];
  const pls = d.price_lists || [];
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="rounded-sm max-w-lg" data-testid="product-links-dialog">
        <DialogHeader>
          <DialogTitle className="font-heading">Can't delete — “{name}” is in use</DialogTitle>
          <DialogDescription>
            Nothing was deleted. {d.product && skus.length > 0 ? `This product still has ${skus.length} item SKU(s). ` : ""}
            Items used on dispatch slips or orders are never deleted. Here is where it is linked:
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3 max-h-[60vh] overflow-y-auto pr-1">
          <Section title="Item SKUs" count={d.product ? skus.length : 0} testid="links-skus">
            {skus.map((s) => <div key={s.id} className="px-2 py-1.5 text-sm">{s.name}</div>)}
          </Section>
          <Section title="Dispatch slips" count={disp.length} testid="links-dispatches">
            {disp.map((x, i) => (
              <div key={i} className="px-2 py-1.5 text-sm flex justify-between gap-2" data-testid={`links-dispatch-${i}`}>
                <span><b>Slip #{x.slip_no}</b> · {x.party}{skus.length > 1 ? ` · ${x.item_name}` : ""}</span>
                <span className="text-slate-500 font-mono-num shrink-0">{x.quantity} pcs · {x.date}</span>
              </div>
            ))}
          </Section>
          <Section title="Orders" count={orders.length} testid="links-orders">
            {orders.map((x, i) => (
              <div key={i} className="px-2 py-1.5 text-sm flex justify-between gap-2">
                <span>{x.order_no ? <b>#{x.order_no} · </b> : null}{x.party}</span>
                <span className="text-slate-500 shrink-0">{x.status} · {x.date}</span>
              </div>
            ))}
          </Section>
          <Section title="Price lists" count={pls.length} testid="links-price-lists">
            {pls.map((n) => <div key={n} className="px-2 py-1.5 text-sm">{n}</div>)}
          </Section>
          {!skus.length && !disp.length && !orders.length && (
            <div className="text-sm text-slate-500">Not linked to any slip or order.</div>
          )}
        </div>
        <DialogFooter>
          <Button onClick={onClose} className="rounded-sm" data-testid="product-links-close-btn">OK</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
