# Factory Order Management ERP — Clone of 1.0.8

An exact copy of the 1.0.8 factory ERP (github.com/anhad592/1.0.8), running as a new, separate app.
It covers customers, products, orders, dispatch, ledgers, price lists, reports and transport routes, with the same screens and behaviour as the original.

## Who it's for
- The factory owner/admin, who runs everything and controls what each user can see and do.
- Staff and dispatch users, who work only in the modules the admin gives them access to.

## Core features and experience
The code is copied over unchanged, so every feature in 1.0.8 comes with it:
- **Login**: Facebook-style login page. Users sign in with an email or username. A one-time email code (OTP) can be switched on per user. There is also a login attestation flow.
- **Dashboard** with an overview of the business.
- **Masters**: Customers, Products, Raw Materials, Suppliers/Vendors.
- **Price lists**: customer price lists and vendor price lists.
- **Orders**: new order entry, an orders list with search, order status, and Estimates.
- **Dispatch**: Dispatch Center, Dispatch Ledger, and the Daily Dispatch Report (single day, or a date range split by day).
- **Ledgers**: customer ledger (payments) and vendor/supplier ledger, plus the Purchase Center.
- **Transport routes** (inside the Daily Report): route planning from the factory location, with an "Avoid railway crossing" option, marked phataks and flyovers, and an editable start point.
- **Users & access**: admin creates users and sets page access and Add/Edit/Delete permissions for each of 10 modules.
- **Admin settings**: Backup & Restore, which is how old data can be brought into the new copy.
- **AI chatbot** inside the app.
- English/Hindi language switch; the app can be installed on a phone (PWA).

## User flow
1. Admin signs in with the new admin login.
2. Admin optionally restores a backup from the old app (Settings → Backup & Restore), or starts entering data from scratch.
3. Admin creates staff users and ticks their page access and Add/Edit/Delete permissions.
4. Staff record customers and products, take orders, dispatch them, and record payments and purchases.
5. Admin checks the Daily Dispatch Report and ledgers, and plans delivery routes in the Transport tab.

## UI/UX feel
Same look as 1.0.8: no redesign, the same colours, layout and wording, on desktop and mobile.

## Implementation phases
- **Phase 1 (MVP, built now)**: Copy the full 1.0.8 frontend and backend into this project unchanged and get it running in the preview. Start with an empty database and one new admin login. Connect OTP emails to Emergent Managed Email, and connect the AI chatbot to the Emergent LLM key. Check that the main screens load, and that login, creating an order and the dispatch report all work.
- **Phase 2**: Bring in the user's real data through Backup & Restore. Do a full check of every module against the original. Fix anything that behaves differently (for example, hiding Add buttons from users who don't have permission to add).
- **Phase 3**: Optional improvements the user asks for, such as JK Products branding on the login page.

## Assumptions
- "As it is" means the 1.0.8 code is used exactly as written, including its known quirks. Nothing is redesigned or rewritten.
- The database starts empty: no customers, orders or old users. Old data can be brought in later through Backup & Restore.
- One new admin account is created with username `admin` and a temporary password. The password is shared in the build summary, and the admin should change it after first login. A restored backup may replace this login with the accounts from that backup.
- OTP emails go through Emergent Managed Email instead of the original Gmail account. The email shows the app's name, but the sender address is a shared Emergent address, not the factory's Gmail. OTP stays off for users by default, the same as the original.
- The AI chatbot uses the Emergent LLM key, which is billed to the account's Emergent balance.
- Route planning uses free public map services, just as the original does. If those services are down, the "Avoid railway crossing" option may be skipped for a while.
- The factory start point and the two marked phataks near the factory (Ludhiana area) are kept as the default starting map data.
