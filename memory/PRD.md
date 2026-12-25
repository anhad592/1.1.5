
## 2026-12-21 (clone session)
- Cloned github anhad592/1.1.2 unchanged into /app. Env added: JWT_SECRET, ADMIN_INITIAL_PASSWORD, USER_INITIAL_PASSWORD, APP_TZ; LLM + email keys via managed init. Fresh DB seeded (admin, operator, products, 388 SKUs).
- 2026-12-21: Login fix — backup restore had left users without passwords (KeyError 500). Set admin/JK1=admin123, others=user123. Restoring again will clear them again.
- 2026-12-21: GEMINI_API_KEY configured (secrets). AI chat verified.
- 2026-12-21: "Teach the AI" in AI Learning (components/TeachAI.jsx): db.ai_rules {rule, about, active, source}. CRUD /api/ai-learning/rules (routed db: demo users -> blank DB). Active rules injected as STANDING RULES into planner + responder prompts (ai_service._rules_block). Chat tool save_rule (admin/aiLearning only). Included in backups. Tested iteration_1: 100%.
- 2026-12-22: Fix — item type (A)/(B)/(C) now picked from party LATEST DISPATCH SLIP (ai_tools.party_variant_from_dispatches, source dispatch_history, note shown on confirm card). get_party_history now includes dispatches; planner told not to ask type. Verified iteration_3 (Shree Amba -> SIDE STAND SPLENDOR (B), slip #1904).
- 2026-12-22: AI get_item_buyers includes dispatches. SKU delete blocked if on any dispatch/order; links dialog shows slips/orders/price lists (GET /items/{id}/links, /products/{id}/links). Restore banner for deleted SKUs still on slips (/products/missing-linked, /products/restore-missing; asks first; same-name -> relink). Product code on SKUs (required on new, unique, uppercase, searchable; + Code on old SKUs). Deleted products found in logs: ANHAD, FRONT SEAT CHETAK NEW MODEL, SEAT KUNDA ACTIVA 5G / N/M HD FIX PC, SEAT KUNDA SUPER SPL BS6 (M) PVC FOL, SIDE STAND SPL JK (x2), center stand platina es, ntorq bs6 — none restored (awaiting user). Tested iteration_4: 100%.
- 2026-12-22: Products tab SKU rows: green when product_code filled, red when missing.
- 2026-12-23: Price list Excel export columns: Product Code | Item Name | Price (Rs). Import reads headers (old 2-col still works), saves prices + product codes (uppercase, unique; conflicts reported in toast, price still saved; blank code = unchanged).
- 2026-12-23: Dispatch slips (SlipPreviewDialog + print + PDF share) show [product_code] before item name, codes looked up live via GET /items/codes. Tested iteration_5.
- 2026-12-23: Code search — Dispatch Ledger "Find by product code" (GET /items/by-code/{code}/usage: parties, slips, open orders; slip chips open slip). Orders search matches exact product code. AI resolves items by product code (source "code", skips type/kit/category overrides). Vendor Ledger edit purchase dialog: Delete slip button (reverses raw-material stock). Not run through testing agent (user asked).
- 2026-12-23: Item codes shown in Daily Report lines ([CODE] name) and under each Dispatch row in Dispatch Ledger (CODE xqty). Orders search = customer name only. Not run through testing agent (user asked).
- 2026-12-23: Dispatch Ledger + Vendor Ledger accounting period default From = 2026-04-01, To = today (slip lookup too).
- 2026-12-23: Customer ledger print/PDF (email/WhatsApp) shows item codes x qty under each sale row (via notes). Daily report print already has codes.
- 2026-12-25: Daily Report: Print (A5) button on every slip next to Edit items -> opens SlipPreviewDialog with autoPrint (A5 portrait).
- 2026-12-25: Print slip button moved to party header under TOTAL (one per slip when party has multiple dispatches).
- 2026-12-25: Slip preview auto-fits whole slip on screen (CSS zoom on wrapper, no scroll). Slip print: B/W, A5 page border, 3mm outer margin, blank title while printing, Dispatched-by removed (preview+PDF).
- 2026-12-25: Slip share PDF (email/WhatsApp) pure black & white + 3mm page border on every page (ledger_share._slip_page_border).
- 2026-12-25: Slip preview tap-to-zoom (fit <-> 100% with scroll, hint text). Customer ledger PDF black & white + 3mm page border; ledger browser print B/W + fixed page border.
- 2026-12-25: All ledger prints (customer + vendor via LedgerPrintDialog) set to A4 portrait (210mm width, rows not split). Ledger PDF already A4.

## 2026-12-25 (clone session — repo 1.1.4)
- Cloned github anhad592/1.1.4 unchanged into /app. Env: JWT_SECRET, ADMIN_INITIAL_PASSWORD=1, USER_INITIAL_PASSWORD=user123, APP_TZ=Asia/Kolkata, BACKEND_URL; frontend/.env REACT_APP_BACKEND_URL. EMERGENT_LLM_KEY + EMERGENT_EMAIL_KEY via managed init. GEMINI_API_KEY requested via secrets card. Fresh DB (15 products, 388 SKUs).
- litellm `#sha256=` fragment stripped from requirements.txt (pip resolution).
- 2026-12-25: User restored backup -> passwords wiped (login 500). Reset admin=1, JK1/manoj/order/parneet=user123.
- 2026-12-25: Dispatch slip redesigned to 'ESTIMATE (S)' pad format (image 2): S.No/Item's/Qty/Rate/Per/Amt grid, GR No/date, Transport, Pvt.Mark, Bags, Bill/Cash, TOTAL/GST/G.TOTAL, amount in words; slip no + product codes kept; no Last Bal; no signature line. Preview+print (SlipPreviewDialog.jsx, App.css) + share PDF (ledger_share.render_slip_pdf; payload gains gr_date, mark_label).
- 2026-12-25: Slip column lines drawn by one overlay layer (run to totals, no jog); Rate + Per bold (preview/print/PDF).
- 2026-12-25: Slip item rows (S.No, item name/code/desc, Qty, Rate, Per, Amt) all use .est-strong (700 + 0.4px text-stroke, 13px screen / 11px A5 print) for dark print.
- 2026-12-25: Slip hides GST line (preview/print/PDF) when party price list bill_amount_required=false (e.g. MANCHANDA AUTO PARTS slip #2045). Not run through testing agent (user asked).
- 2026-12-25: Daily Pending Alert now lists ALL dates (no 7-day limit) using Daily Report red rules: non-Ludhiana GR#/bags/pvt mark (bill no. in bill-number mode)/bill amt (if price list requires); Ludhiana bill amt only. 225 pending at time of change; #1767 NEERAJ (02 Dec) included.
- 2026-12-25: Pending Alert card filter chips (All / GR# / Bags / Pvt mark-Bill no. / Bill amt) with counts; client-side filter in PendingAlertCard.jsx. Not run through testing agent (user asked).
- 2026-12-25: Daily 'pending slips' notification in bell (type pending_slips, dedupe pending_slips:<IST day>, counts per missing kind; build_pending cached 60s in server._pending_slips_cached). Tap (admin) -> /admin/settings#pending-alert scrolls to Pending Alert card.
- 2026-12-25: Pending Slips page /pending-slips (any signed-in user; GET /api/pending-slips, cached build_pending) — PendingAlertCard listOnly mode (no email/send). Bell 'pending_slips' notification opens it for everyone. Saving edits uses existing dispatch permissions.
- 2026-12-25: APP_VERSION -> 1.1.5
- 2026-12-25: Purchase Center + Vendor Ledger edit-purchase line items: phone layout stacks each line (full-width raw-material search, Qty/Unit/Rate below, labels); desktop suggestions no longer clipped (removed overflow-hidden).
- 2026-12-25: Daily Report group header on phone: Print slip buttons moved to their own row under party info (no overlap with Missing badge); desktop unchanged.
- 2026-12-25: Daily Report group header phone: party info full first row (name on one line), Total (left) + Print slip (right) on row below.
- 2026-12-25: Daily Report party header slimmer on phone: badge+city+transport+pricelist in one wrapping row; '₹ total · pcs' inline + compact Print button same row; less padding. Desktop unchanged.
- 2026-12-25: Daily Report item table phone: tighter padding, 13px text, numbers nowrap — Line ₹ no longer cut off.
