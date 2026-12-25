import { printElement } from "@/lib/print";
import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter,
} from "@/components/ui/dialog";
import { X, Printer, FileText } from "lucide-react";
import ShareDocumentButtons from "@/components/ShareDocumentButtons";
import { amountInWords } from "@/lib/numWords";

// S.No | Item | Qty | Rate | Per | Amt — shared by the item table and the blank filler below it
const EST_COLS = ["7%", "51%", "9%", "11%", "7%", "15%"];

const fmtINR = (v) => Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });

function fmtDateOnly(iso) {
  if (!iso) return "—";
  try {
    const d = new Date(iso);
    const dd = String(d.getDate()).padStart(2, "0");
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    return `${dd}/${mm}/${d.getFullYear()}`;
  } catch { return iso; }
}

// Printable dispatch slip preview. slipRow = { id, when, raw: dispatch }, party = customer.
export default function SlipPreviewDialog({ slipRow, party, onClose, autoPrint = false }) {
  const [codes, setCodes] = useState({});
  useEffect(() => {
    if (!slipRow) return;
    const done = () => { if (autoPrint) setTimeout(() => printElement("slip-print-area", "3mm", "A5 portrait"), 350); };
    api.get("/items/codes").then(({ data }) => setCodes(data || {})).catch(() => setCodes({})).finally(done);
  }, [slipRow, autoPrint]);
  // Fit the whole slip on screen (no scrolling): shrink it with CSS zoom.
  const headRef = useRef(null);
  const footRef = useRef(null);
  const fitRef = useRef(null);
  const [zoom, setZoom] = useState(1);
  const [zoomed, setZoomed] = useState(false);
  const zoomedRef = useRef(false);
  zoomedRef.current = zoomed;
  useEffect(() => { setZoomed(false); }, [slipRow]);
  useLayoutEffect(() => {
    if (!slipRow) return;
    const fit = () => {
      const el = fitRef.current;
      if (!el) return;
      el.style.zoom = 1;
      const natural = el.scrollHeight;
      const avail = window.innerHeight * 0.96 - (headRef.current?.offsetHeight || 0) - (footRef.current?.offsetHeight || 0) - 24;
      const z = natural > avail ? Math.max(0.35, avail / natural) : 1;
      el.style.zoom = zoomedRef.current ? 1 : z;
      setZoom(z);
    };
    const id = requestAnimationFrame(fit);
    window.addEventListener("resize", fit);
    return () => { cancelAnimationFrame(id); window.removeEventListener("resize", fit); };
  }, [slipRow, codes]);
  return (
        <Dialog open={!!slipRow} onOpenChange={(o) => { if (!o) onClose(); }}>
          <DialogContent
            className="rounded-sm max-w-2xl max-h-[96vh] overflow-hidden p-0 flex flex-col gap-0"
            data-testid="slip-preview-dialog"
          >
            <div ref={headRef} className="shrink-0 no-print">
            <DialogHeader className="px-5 pt-5 pb-3 border-b border-slate-200 no-print">
              <DialogTitle className="font-heading flex items-center gap-2 text-slate-900">
                <FileText className="w-5 h-5 text-[#E65100]" /> Dispatch Slip
              </DialogTitle>
              <DialogDescription className="text-xs text-slate-500">
                Preview · Tap <span className="font-bold">Print</span> to save / print this slip.
                Long-press a row in the ledger to Edit or Delete it instead.
                {zoom < 1 && (
                  <span className="block mt-1 font-bold text-[#E65100]" data-testid="slip-zoom-hint">
                    {zoomed ? "Zoomed in — scroll to read, tap the slip to fit it again." : "Tap the slip to zoom in and read small text."}
                  </span>
                )}
              </DialogDescription>
            </DialogHeader>
            </div>

            {slipRow && (() => {
              const _hay = `${slipRow.raw.customer_city || ""} | ${party?.city || ""} | ${party?.location || ""} | ${party?.address || ""}`.toLowerCase();
              const isLudhianaSlip = /\bludhiana\b/.test(_hay);
              const billRequired = slipRow.raw.bill_amount_required !== false;
              return (
              <div className={`flex-1 min-h-0 ${zoomed ? "overflow-auto" : "overflow-hidden"}`} data-testid="slip-scroll-box">
              <div
                ref={fitRef}
                style={{ zoom: zoomed ? 1 : zoom }}
                onClick={() => { if (zoom < 1) setZoomed((z) => !z); }}
                className={`shrink-0 ${zoom < 1 ? (zoomed ? "cursor-zoom-out" : "cursor-zoom-in") : ""}`}
                title={zoom < 1 ? (zoomed ? "Tap to fit whole slip" : "Tap to zoom in") : undefined}
                data-testid="slip-fit-wrapper"
              >
              <div id="slip-print-area" className="px-6 py-5 print-target bg-white">
                {(() => {
                  const items = slipRow.raw.items || [];
                  const billAmount = Number(slipRow.raw.total_value || 0);
                  const lineAmount = items.reduce((s, it) => {
                    const qty = Number(it.quantity || 0);
                    const net = Number(it.net_unit_price || it.unit_price || 0);
                    return s + (Number(it.line_value) || net * qty);
                  }, 0);
                  // GST is the 18% portion of a GST-inclusive bill amount (exact 18/118 ratio).
                  const gst = Math.round((billAmount * 18) / 118);
                  const grandTotal = Math.round(lineAmount + gst);
                  const cashAmount = Math.max(0, grandTotal - billAmount);
                  const billMode = !!party?.bill_number_mode;
                  const markValue = billMode ? (slipRow.raw.bill_number || "") : (party?.private_mark || "");
                  const bagCount = Number(slipRow.raw.bag_count || 0);
                  const grNo = !isLudhianaSlip ? (slipRow.raw.gr_number || "") : "";
                  const grDate = !isLudhianaSlip && slipRow.raw.gr_date ? fmtDateOnly(slipRow.raw.gr_date) : "";
                  const city = [party?.city || slipRow.raw.customer_city, party?.location].filter(Boolean).join(", ");
                  const cell = "px-2";
                  return (
                    <div className="est-box border-2 border-black text-[12px] text-black flex flex-col" data-testid="slip-estimate-box">
                      {/* Title row */}
                      <div className="flex items-end justify-between border-b-2 border-black px-3 py-1.5">
                        <div className="font-heading text-xl font-extrabold tracking-wide" data-testid="slip-title">ESTIMATE (S)</div>
                        <div className="text-[11px] font-semibold">Duplicate Copy</div>
                      </div>
                      {/* Party + date */}
                      <div className="grid grid-cols-[1fr_auto] border-b-2 border-black">
                        <div className="px-3 py-2">
                          <div className="font-extrabold text-[14px] uppercase" data-testid="slip-party-name">M/S {slipRow.raw.customer_name || party?.name || "—"}</div>
                          {city && <div className="font-bold uppercase">{city}</div>}
                          {party?.address && <div className="text-[11px]">{party.address}</div>}
                          {party?.phone && <div className="text-[11px]">Ph: {party.phone}</div>}
                        </div>
                        <div className="border-l-2 border-black px-3 py-2 min-w-[150px]">
                          <div className="flex gap-2 items-baseline"><span className="font-semibold">Date:</span><span className="font-extrabold text-[15px]" data-testid="slip-date">{fmtDateOnly(slipRow.when)}</span></div>
                          <div className="flex gap-2 items-baseline mt-0.5"><span className="font-semibold">Slip No.:</span><span className="font-mono font-bold" data-testid="slip-number">{slipRow.raw.slip_no ?? slipRow.id.slice(0,8).toUpperCase()}</span></div>
                        </div>
                      </div>
                      {/* Items */}
                      <div className="est-items relative flex-1 flex flex-col">
                        {/* One layer draws every column line from the header down to the totals */}
                        <div className="absolute inset-0 grid pointer-events-none" style={{ gridTemplateColumns: EST_COLS.join(" ") }} data-testid="slip-column-lines">
                          {EST_COLS.map((_, i) => (
                            <div key={i} className={i < EST_COLS.length - 1 ? "border-r border-black" : ""} />
                          ))}
                        </div>
                        <table className="w-full border-collapse text-[12px] table-fixed">
                          <colgroup>
                            {EST_COLS.map((w, i) => <col key={i} style={{ width: w }} />)}
                          </colgroup>
                          <thead>
                            <tr className="font-semibold border-b-2 border-black">
                              <th className="px-1 py-1 text-center">S.No.</th>
                              <th className="px-2 py-1 text-center">ITEM'S</th>
                              <th className="px-2 py-1 text-right">QTY.</th>
                              <th className="px-2 py-1 text-right">Rate</th>
                              <th className="px-1 py-1 text-center">Per</th>
                              <th className="px-2 py-1 text-right">AMT.</th>
                            </tr>
                          </thead>
                          <tbody>
                            {items.map((it, i) => {
                              const qty = Number(it.quantity || 0);
                              const net = Number(it.net_unit_price || it.unit_price || 0);
                              const line = Number(it.line_value || (net * qty));
                              return (
                                <tr key={i} className="align-top" data-testid={`slip-item-row-${i}`}>
                                  <td className={`${cell} pt-1.5 text-center font-bold est-strong`}>{i + 1}</td>
                                  <td className={`${cell} pt-1.5`}>
                                    <div className="font-bold est-strong">
                                      {codes[it.item_id] && (
                                        <span className="font-mono-num font-bold mr-1.5" data-testid={`slip-item-code-${i}`}>[{codes[it.item_id]}]</span>
                                      )}
                                      {it.item_name}
                                    </div>
                                    {it.description && (
                                      <div className="font-bold est-strong uppercase mt-0.5" data-testid={`slip-item-desc-${i}`}>{it.description}</div>
                                    )}
                                  </td>
                                  <td className={`${cell} pt-1.5 text-right tabular-nums font-bold est-strong`}>{qty}</td>
                                  <td className={`${cell} pt-1.5 text-right tabular-nums font-bold est-strong`}>{net.toFixed(2)}</td>
                                  <td className={`${cell} pt-1.5 text-center font-bold est-strong`}>PCS</td>
                                  <td className={`${cell} pt-1.5 text-right tabular-nums font-bold est-strong`}>{line.toFixed(2)}</td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                        {/* Blank area below the items; the column lines above run through it */}
                        <div className="est-filler flex-1 min-h-[180px]" data-testid="slip-column-filler" />
                      </div>
                      {/* Footer: transport/mark/bill-cash (left) + totals (right) */}
                      <div className="grid grid-cols-[1fr_minmax(200px,42%)] border-t-2 border-black">
                        <div className="border-r-2 border-black flex flex-col">
                          <div className="px-3 py-1.5 space-y-0.5 text-[11px] flex-1">
                            {!isLudhianaSlip && (
                              <div className="flex gap-2" data-testid="slip-gr"><span className="w-16">G.R.No.</span><span className="font-mono">{grNo || "—"}</span>{grDate && <span className="ml-auto">/ {grDate}</span>}</div>
                            )}
                            <div className="flex gap-2"><span className="w-16 shrink-0">Transport</span><span className="font-bold uppercase" data-testid="slip-transport">{slipRow.raw.transport_name || party?.transport_name || "—"}</span></div>
                            {!isLudhianaSlip && (
                              <>
                                <div className="flex gap-2 items-baseline"><span className="w-16 shrink-0">{billMode ? "Bill No." : "Pvt.Mark"}</span><span className="font-extrabold text-[15px]" data-testid="slip-private-mark">{markValue || "—"}</span></div>
                                <div className="flex gap-2"><span className="w-16 shrink-0">Bags</span><span className="font-bold tabular-nums" data-testid="slip-bag-count">{bagCount > 0 ? bagCount : "—"}</span></div>
                              </>
                            )}
                          </div>
                          {billRequired && (
                            <div className="border-t-2 border-black px-3 py-1.5 font-extrabold uppercase text-[12px]" data-testid="slip-bill-cash-box">
                              <div className="flex justify-between gap-4"><span>Bill Amount</span><span className="tabular-nums">{fmtINR(billAmount)}.00</span></div>
                              {cashAmount > 2 && (
                                <div className="flex justify-between gap-4"><span>Cash Amount</span><span className="tabular-nums">{cashAmount.toLocaleString("en-IN")}.00</span></div>
                              )}
                            </div>
                          )}
                        </div>
                        <div className="flex flex-col font-extrabold text-[12px]">
                          <div className="flex justify-between px-3 py-1.5"><span>TOTAL</span><span className="tabular-nums" data-testid="slip-total">{lineAmount.toFixed(2)}</span></div>
                          {billRequired ? (
                            <div className="flex justify-between px-3 py-1.5 flex-1"><span>GST</span><span className="tabular-nums" data-testid="slip-gst">{gst.toFixed(2)}</span></div>
                          ) : (
                            <div className="flex-1" />
                          )}
                          <div className="flex justify-between px-3 py-1.5 border-t-2 border-black text-[14px]"><span>G. TOTAL</span><span className="tabular-nums" data-testid="slip-grand-total">{grandTotal.toLocaleString("en-IN")}.00</span></div>
                        </div>
                      </div>
                      {/* Amount in words */}
                      <div className="border-t-2 border-black px-3 py-1.5 text-[12px]" data-testid="slip-amount-words">{amountInWords(grandTotal)}</div>
                      {slipRow.raw.notes && (
                        <div className="border-t border-black px-3 py-1 text-[11px] italic">
                          <span className="font-bold not-italic">Notes:</span> {slipRow.raw.notes}
                        </div>
                      )}
                    </div>
                  );
                })()}
              </div>
              </div>
              </div>
              );
            })()}

            <div ref={footRef} className="shrink-0 no-print">
            <DialogFooter className="px-5 py-3 border-t border-slate-200 bg-slate-50 no-print gap-2 flex-wrap sm:flex-nowrap">
              <Button
                variant="outline"
                onClick={() => onClose()}
                data-testid="slip-close-btn"
                className="rounded-sm"
              >
                <X className="w-4 h-4 mr-1" /> Close
              </Button>
              {slipRow && (() => {
                const billAmount = Number(slipRow.raw.total_value || 0);
                const lineAmount = (slipRow.raw.items || []).reduce((s, it) => {
                  const qty = Number(it.quantity || 0);
                  const net = Number(it.net_unit_price || it.unit_price || 0);
                  return s + (Number(it.line_value) || net * qty);
                }, 0);
                const gst = Math.round((billAmount * 18) / 118);
                const grandTotal = Math.round(lineAmount + gst);
                const cashAmount = Math.max(0, grandTotal - billAmount);
                const partyName = slipRow.raw.customer_name || party?.name || "party";
                const _hay2 = `${slipRow.raw.customer_city || ""} | ${party?.city || ""} | ${party?.location || ""} | ${party?.address || ""}`.toLowerCase();
                const isLudhianaShare = /\bludhiana\b/.test(_hay2);
                return (
                  <ShareDocumentButtons
                    endpointBase="/slip"
                    documentLabel="Dispatch Slip"
                    testIdPrefix="slip-share"
                    partyName={partyName}
                    defaultEmail={party?.email || ""}
                    defaultPhone={party?.phone || ""}
                    payload={{
                      slip_no: slipRow.raw.slip_no != null
                        ? String(slipRow.raw.slip_no)
                        : String(slipRow.id || "").slice(0, 8).toUpperCase(),
                      date: slipRow.when || null,
                      gr_number: isLudhianaShare
                        ? null
                        : (slipRow.raw.gr_number
                          ? String(slipRow.raw.gr_number)
                          : null),
                      gr_date: isLudhianaShare ? null : (slipRow.raw.gr_date || null),
                      party: {
                        name: partyName,
                        phone: party?.phone || null,
                        city: party?.city || null,
                        location: party?.location || null,
                        address: party?.address || null,
                      },
                      transport_name:
                        slipRow.raw.transport_name ||
                        party?.transport_name ||
                        null,
                      dispatched_by: slipRow.raw.dispatched_by || null,
                      items: (slipRow.raw.items || []).map((it) => ({
                        item_name: it.item_name != null ? String(it.item_name) : null,
                        item_code: codes[it.item_id] || null,
                        description:
                          it.description != null && it.description !== ""
                            ? String(it.description)
                            : null,
                        quantity: Number(it.quantity) || 0,
                        unit_price: Number(it.unit_price) || 0,
                        net_unit_price:
                          Number(it.net_unit_price || it.unit_price) || 0,
                        line_value:
                          Number(it.line_value) ||
                          (Number(it.net_unit_price || it.unit_price) || 0) *
                            (Number(it.quantity) || 0),
                      })),
                      bill_amount_required: slipRow.raw.bill_amount_required !== false,
                      bill_amount: billAmount,
                      cash_amount: cashAmount,
                      line_amount: lineAmount,
                      gst,
                      grand_total: grandTotal,
                      total_pcs: Number(slipRow.raw.total_pcs || 0),
                      private_mark: isLudhianaShare
                        ? null
                        : (party?.bill_number_mode
                            ? (slipRow.raw.bill_number || null)
                            : (party?.private_mark || null)),
                      bag_count: isLudhianaShare ? 0 : Number(slipRow.raw.bag_count || 0),
                      mark_label: party?.bill_number_mode ? "Bill No." : "Pvt.Mark",
                      notes: slipRow.raw.notes != null && slipRow.raw.notes !== ""
                        ? String(slipRow.raw.notes)
                        : null,
                    }}
                  />
                );
              })()}
              <Button
                onClick={() => printElement("slip-print-area", "3mm", "A5 portrait")}
                data-testid="slip-print-btn"
                className="bg-[#E65100] hover:bg-[#CC4800] text-white rounded-sm"
              >
                <Printer className="w-4 h-4 mr-1.5" /> Print
              </Button>
            </DialogFooter>
            </div>
          </DialogContent>
        </Dialog>
  );
}
