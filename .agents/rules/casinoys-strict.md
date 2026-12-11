\# CasinOYS Strict Development Rules (Antigravity CLI Edition)



\## 1. Frontend \& State Management (Next.js 14 + Zustand)

\- \*\*State First\*\*: ALWAYS use `Zustand` for state management. Achieve 0-latency feel via Optimistic UI updates BEFORE async calls.

\- \*\*Routing\*\*: DO NOT use Next.js native router (`next/link` or `next/router`) for standard view switching. MUST use `currentView` SPA state in Zustand.

\- \*\*Debouncing\*\*: API buttons MUST have `isActionLocked` (2s debouncer) to prevent spam.

\- \*\*Aesthetics\*\*: Strictly adhere to a Web3 cyberpunk aesthetic using Tailwind CSS (Dark theme, neon green/black accents, Framer Motion animations).



\## 2. Backend \& API Constraints (FastAPI)

\- \*\*Routing prefix\*\*: FastAPI routers in `backend/routers/` MUST NOT have `/api` prefix.

\- \*\*Math Integrity\*\*: Do not alter core economic formulas (e.g., `Cost = 12,500 \* (VIP^2)`, Fever Threshold limits). 



\## 3. Database \& Security (Supabase)

\- \*\*Query Safety\*\*: Database queries MUST use `.maybeSingle()` (TS) or `.maybe\_single()` (Py) for single-record fetching.

\- \*\*Burn-on-Use\*\*: Verification codes (AuthBridge/app-bind) MUST be physically deleted (`.delete()`) after use. DO NOT use `is\_used` flags.



\## 4. Execution Protocol

\- Never output partial code blocks. Provide complete, runnable code segments.

\- If existing schema or core logic context is missing, stop and prompt the user to provide the relevant files. DO NOT hallucinate database structures.

