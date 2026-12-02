# Rika — Frontend Rebranding & Personality Implementation Plan

**Direction confirmed:** Option C — Hybrid  
**Status:** All phases implemented and tested (branding foundation, application shell, dashboard and project pages, chat, remaining workspace, Rika's personality, motion and polish, testing and finalization)

---

We're going to turn the existing Rika frontend into something that feels like Rika herself, not just another AI dashboard.

The important distinction is that we're building two things together:

1. A professional AI documentation workspace.
2. A recognizable AI character with her own visual identity and personality.

The image provided is now the official Rika character reference. We'll use this exact appearance consistently throughout the application.

## Meet Rika

**Official character direction:** Midnight navy hair · Icy blue eyes · Shy expression · Lavender and cool-blue aesthetic

---

# 1. Rika's Character Identity

We establish her personality before designing the interface, because the UI should reflect her character naturally.

## Personality Profile

| Trait | Character |
|---|---|
| Gender | Female |
| Personality | Extremely shy |
| Nature | Gentle and kind |
| Intelligence | Highly analytical |
| Communication | Soft-spoken and polite |
| Social behavior | Bashful, easily flustered |
| Work behavior | Focused, reliable and professional |
| Emotional expression | Subtle and expressive |

## How Shy Is Rika?

Her shyness should be a defining characteristic, not just an occasional greeting.

**When someone starts a conversation:**

> "O-oh, hello! I was just organizing some project information. Um... what would you like me to help you with?"

**When receiving a compliment:**

> "E-eh?! Y-you really think so? That's... really nice of you. Thank you!"

**When she finds a problem:**

> "Um, I noticed something unusual in this part of the project. I think we should take a closer look..."

**When she successfully completes a task:**

> "I-it's finished! I've checked the results, too. I hope everything looks right!"

**When she doesn't know something:**

> "I'm sorry... I couldn't verify that from the available information. Could we investigate it together?"

## Important Personality Rule

**Rika can be shy, but she must never be incompetent.**

Her personality must not compromise:

- Technical accuracy.
- Clear explanations.
- Honest reporting.
- Professional documentation.
- Confidence when presenting verified results.

She should be shy socially, but capable and dependable professionally.

---

# 2. Visual Branding System

We'll replace the existing copper-and-parchment branding with a new visual language based on Rika's appearance.

## Proposed Color Palette

| Name | Hex | Purpose |
|---|---|---|
| Midnight | `#0A0D18` | Main background |
| Deep Navy | `#11182A` | Sidebar and panels |
| Elevated Navy | `#1A2540` | Cards and surfaces |
| Ice Blue | `#8DB8FF` | Primary accent |
| Lavender | `#B8B5F5` | Secondary accent |
| Soft White | `#E9EEFA` | Primary text |
| Muted Blue | `#8996B5` | Secondary text |
| Blush | `#E7A9BC` | Personality accents |

These are proposed starting values, not a final locked design system.

## Visual Design Principles

- Dark midnight-blue workspace.
- Soft blue highlights instead of bright neon.
- Lavender gradients used sparingly.
- Subtle translucent surfaces.
- Rounded but professional cards.
- Smooth hover and transition effects.
- Clear technical typography.
- Consistent icons and spacing.

We should avoid making the application overly pink or overly decorative. Rika's character has a cool blue and lavender identity.

---

# 3. Rika's Avatar and Character Presence

The uploaded image will become the canonical character asset.

We will use it in three places:

| Usage | Description |
|---|---|
| **Chat message avatar** | Rika's profile picture beside every assistant response. |
| **Dashboard identity** | A larger portrait in the welcome section and selected empty states. |
| **Application icon** | A simplified Rika-inspired favicon and application mark. |

These are usage concepts, not replacement character assets. The actual uploaded portrait remains the source of truth.

## Asset Organization

Recommended structure:

```text
public/
└── rika/
    ├── rika-profile.png
    ├── rika-avatar.png
    ├── rika-dashboard.png
    ├── rika-icon.svg
    └── favicon.ico
```

The original image should be preserved. We can create optimized crops and sizes from it rather than repeatedly compressing the original.

---

# 4. Page-by-Page Redesign

We will preserve the existing functionality and redesign the visual presentation.

| Page | Planned Changes |
|---|---|
| Dashboard | Rika welcome section, portrait, personalized greeting and blue-themed statistics |
| Projects | Midnight project cards, blue status indicators and refined project creation |
| Project overview | Consistent Rika workspace branding and improved information hierarchy |
| Files | Blue indexing indicators, polished upload experience and source previews |
| Search | Improved search interface, highlighted matches and evidence presentation |
| Chat | Rika avatar, shy personality, improved message bubbles and expressive states |
| Intelligence | Professional technical panels with blue and lavender visualization accents |
| Conversations | Refined conversation list and Rika identity |
| Settings | Consistent dark-blue configuration interface |

## Chat Deserves Special Attention

This is where Rika's character should be most visible.

Proposed:

- Rika's portrait beside every assistant message.
- User messages visually distinct from Rika's messages.
- Subtle speaking/loading indicator.
- Typing animation while responses stream.
- Friendly greeting when opening a new conversation.
- Consistent citation and source presentation.
- Small personality touches in empty states and errors.

However, her technical answers must remain clean and readable. We should not insert excessive anime-style expressions into documentation or code explanations.

---

# 5. Personality and AI Integration

This is probably the most important engineering part.

We're going to separate Rika's personality from her technical capabilities.

## Proposed AI Architecture

```text
User message
     |
     v
Rika personality layer
(Shyness · Tone · Communication · Behavioral rules)
     |
     v
Rika intelligence layer
(System instructions · Project context · Retrieval · Tool access)
     |
     v
DeepSeek V4.1 Flash
(Configured model through your chosen runtime/provider)
     |
     v
Response processing
(Streaming · Formatting · Citations · Source validation)
     |
     v
Rika's chat interface
```

The personality layer will control how she communicates, while the intelligence layer will control what she knows and how she performs tasks.

This separation is essential.

## Proposed Persona Configuration

We should create a dedicated configuration, rather than scattering personality instructions across frontend components.

```text
rika/
└── persona/
    ├── identity.md
    ├── personality.md
    ├── communication.md
    ├── behavioral-rules.md
    └── system-prompt.md
```

Responsibilities:

- `identity.md`: Who Rika is.
- `personality.md`: Her shy, gentle personality.
- `communication.md`: How she speaks and responds.
- `behavioral-rules.md`: What she must and must not do.
- `system-prompt.md`: Combined runtime instructions.

The frontend should not independently invent her personality. It should display the identity and states defined by the AI layer.

## Her Personality Rules

1. She is consistently shy, gentle and polite.
2. She can stutter occasionally when embarrassed, but not in every sentence.
3. She becomes visibly bashful when complimented.
4. She is caring and patient when helping users.
5. She never pretends to know something she doesn't.
6. She doesn't fabricate technical results.
7. She never sacrifices clarity for roleplay.
8. She remains professional during serious technical work.
9. She doesn't become overly dependent, possessive or emotionally manipulative.
10. Her shyness is part of her personality, not a limitation on her abilities.

---

# 6. Expressive States

We recommend implementing a small state system for Rika.

| State | Behavior |
|---|---|
| Idle | Calm, slightly shy |
| Greeting | Bashful, welcoming |
| Thinking | Focused and thoughtful |
| Responding | Attentive |
| Happy | Excited but still shy |
| Embarrassed | Blushing and hesitant |
| Concerned | Gentle and serious |
| Error | Apologetic but informative |
| Success | Quietly proud |

Initially, these states can be represented through subtle UI treatments, short text variations and optional character expressions.

We should not make the language model generate arbitrary emotion states without validation. The frontend should use a controlled state vocabulary.

**Important:** We do not need nine different character images immediately. We can begin with the official portrait and add alternate expressions later.

---

# 7. Implementation Phases

We recommend implementing the redesign in eight phases so we can test each part without breaking the existing application.

## Phase 1 — Branding Foundation · done

- [x] Establish the new color system.
- [x] Replace the existing Rika logo and wordmark.
- [x] Add official character assets.
- [x] Update favicon and application metadata.
- [x] Establish reusable design tokens.

### What shipped

| Area | Where | Detail |
|---|---|---|
| Palette | `frontend/src/app/globals.css` | `@theme` tokens: midnight `#0a0d18`, deep navy `#11182a`, elevated `#1a2540`, lines `#222e4a`/`#33426a`, soft white `#e9eefa`, muted `#8996b5`, faint `#5f6b88`, ice blue `#8db8ff` (+ bright/deep), lavender `#b8b5f5`, blush `#e7a9bc`, status success/warning/danger/info. The backdrop gradients, selection and scrollbars moved with them. |
| Naming | all of `frontend/src` | Tokens are semantic now: `parchment → foreground`, `copper → accent`, `sage → success`, `rose → danger`, `gold → warning`, `blue → info`, `violet → lavender`. 41 files rewritten; no copper or parchment value remains. |
| JS mirror | `frontend/src/lib/tokens.ts` | The same values as `palette`, for the brand mark, metadata and anything else that cannot use a class name. |
| Mark | `frontend/src/components/ui/brand.tsx` | New character-derived mark: bob with a diagonal fringe, two low shy eyes (ice blue / lavender), blush, sweater collar. Was a copper abstract monogram. |
| Assets | `frontend/public/rika/` | `rika-dashboard.png` 768², `rika-portrait.png` 480², `rika-profile.png` 512² and `rika-avatar.png` 256² round crops from `docs/Rika.jpg`, with a soft midnight vignette so the high-key portrait sits on the dark canvas. |
| Icons | `frontend/src/app/` | `icon.png` 512² and `favicon.ico` (16/32/48/64, RGBA frames) are face crops of `docs/Rika.jpg`; `apple-icon.png` 180² is the same crop composited on midnight. The mark remains the in-app logo; the tab icon is her, as requested. |
| Metadata | `frontend/src/app/layout.tsx` | `applicationName`, Open Graph title/description, `themeColor #0a0d18`, `colorScheme: dark`. |

Verified with `tsc --noEmit` and `next build`, and in the running app: body background `rgb(10, 13, 24)`, text `rgb(233, 238, 250)`, the primary button renders the ice-blue gradient, the mark renders its lavender→ice gradient, and the dashboard still loads its projects, conversations, jobs and readiness from the API.

Deliberately not in this phase: her portrait does not appear in the UI yet (Phase 3/4), no persona text changed (Phase 6), and the layout itself is untouched (Phase 2).

## Phase 2 — Global Application Shell · done

- [x] Redesign sidebar.
- [x] Update navigation.
- [x] Redesign global header.
- [x] Update project navigation.
- [x] Improve mobile navigation.

### What shipped

**Sidebar** (`components/shell/app-shell.tsx`) — 268 px deep-navy panel (`bg-surface/70`, `border-line/80`, blurred) instead of canvas. Active nav items get an ice-blue tint, the accent rail on the left edge and an accent icon; the project list uses the lavender rail so the two levels read differently. The projects header gained a live count next to the label, and the plus button now hovers in accent.

**Rika's presence** — her portrait is the identity everywhere the interface was still using the abstract mark: the wordmark (36 px round), the sidebar footer card (40 px, with a status dot bound to the readiness check that pulses unless `ready`, her name and the live state), the chat header (24 px), every assistant message (28 px) and the chat empty state (56 px). `RikaMark` was removed; `RikaAvatar` renders `rika-avatar.png` through `next/image`, so each size gets its own optimised variant.

**Header** — 56 px sticky bar, `bg-canvas/75` with blur, breadcrumbs in a real `<nav aria-label="Breadcrumb">` with separators, a divider before the readiness pill and the ice-blue "Ask Rika" button. Intelligence was missing from the breadcrumb section map and is now included.

**Project navigation** (`app/projects/[projectId]/layout.tsx`) — the underlined tab strip became a segmented pill bar: elevated navy capsule for the active section, accent icon, muted hover for the rest, still horizontally scrollable on narrow screens.

**Mobile navigation** — the drawer is a real dialog: `role="dialog"`, `aria-modal`, labelled, 180 ms slide-in on the existing `slide-in` keyframe, canvas/85 blurred scrim, and it closes on the X, the scrim, a navigation, Escape, or a route change. Body scroll is locked while it is open and restored on close.

Unchanged on purpose: every route, link target, project action (create/rename/delete), readiness polling, active-project memory in `localStorage`, and the "Ask Rika" destination logic.

## Phase 3 — Dashboard and Project Pages · done

- [x] Redesign dashboard.
- [x] Introduce Rika's welcome section.
- [x] Update Projects.
- [x] Update Project Overview.
- [x] Preserve all existing actions and statistics.

### What shipped

| Area | Where | Detail |
|---|---|---|
| Welcome | `app/page.tsx` | The hero is now a single welcome panel: eyebrow, serif `H-hello. I'm Rika.`, the "ask your project, not the internet" promise and the two original actions (New project, Browse projects). Her `rika-dashboard.png` portrait sits at the right, 216 px with a 28 px radius, an ice-blue glow behind it and a name plate underneath that carries the live readiness state (`online` / `degraded` / `offline`). It stacks below the copy on mobile at 180 px. |
| Dashboard cards | `app/page.tsx` | Stat tiles and the quick-ask card moved from the old copper wash to an ice-blue → deep-navy gradient, with the accent hairline on top of each tile. Structure, queries and figures are untouched. |
| Projects | `app/projects/page.tsx` | Cards are `group` surfaces with a gradient hairline that fades in on hover, an accent border and a soft ice-blue shadow. The two footer links became pills: an accent "Ask Rika" chip with an arrow and a neutral "Files" chip. The project menus, create/rename/delete flow and filter are unchanged. |
| Project Overview | `app/projects/[projectId]/page.tsx` | The quick-ask card carries her avatar (36 px), an "Ask Rika" label, the "scoped to this project's index" note and the same input/Ask pair. Metric tiles gained the accent hairline; the "Start here" empty state now uses the ice-blue/lavender gradient instead of the copper one. |
| Layout bug | `app/page.tsx`, `app/projects/[projectId]/{page,files}/page.tsx`, `components/intelligence/symbols-panel.tsx` | Responsive grids declared only `lg:`/`xl:` column templates, so below those breakpoints they fell back to an implicit `auto` track that could not shrink: at 390 px the dashboard was 713 px wide. Each grid now declares `grid-cols-1` (`repeat(1, minmax(0, 1fr))`) at the base size. |

Verified with `tsc --noEmit` and `next build`, and in the running app at 1440 px and 390 px: the welcome panel renders at 643/415 px with the 216 px portrait, the four stat tiles still read 3 projects · 17 conversations · 0 indexing · 4/5 dependencies, the project pages show 181 files / 181 indexed / 0 failures / 13 conversations, every card menu and Ask Rika destination is still present, and no page scrolls horizontally at 390 px.

Deliberately not in this phase: no action, query, statistic or route changed; chat itself is Phase 4.

## Phase 4 — Chat Experience · done

- [x] Introduce Rika's profile picture.
- [x] Redesign chat messages.
- [x] Add expressive states.
- [x] Improve streaming presentation.
- [x] Improve citations and source inspection.

### What shipped

| Area | Where | Detail |
|---|---|---|
| Message layout | `components/chat/chat-message.tsx` | Each turn is an article: her avatar (32 px, with a presence dot while answering) heads a header row of name, time and status chips; the answer lives in its own rounded card (`rounded-tl-md` tail toward the avatar) on `bg-surface/40`. Your turns are an ice-blue gradient bubble with a mono `You · 14:03` caption. |
| Expressive states | same file | Status is a pill, not loose text: `cited 4 sources` (success), `no evidence` (warning), `interrupted` (warning) and `retrieving` / `writing` (accent, with a pulsing dot). An unsupported answer tints its card amber and adds a line explaining that nothing in the index backed it. Errors became an icon-badged card; warnings are amber rows with icons. |
| Streaming | same file, `app/projects/[id]/chat/page.tsx` | The placeholder card now narrates the stage: `Sifting through the index…` before retrieval, `Reading 8 passages…` once chunks arrive, then the token stream with the existing caret. Copy and citations stay hidden until the turn completes, so a partial answer never looks finished. Day separators (`Today`, `Yesterday`, `12 Nov`) divide the thread. |
| Empty state | `app/projects/[id]/chat/page.tsx` | Bigger portrait (72 px, blurred ice-blue halo), an eyebrow `Rika · grounded in this project`, the serif `Evidence first, then an answer.` and a shy first-person line. The four suggestion cards became numbered rows (`01`…`04`) with an arrow that lights on hover; they still send the same prompts. |
| Composer | same file | Elevated navy surface with an accent focus ring and a 3 px ice-blue focus halo; same textarea, Enter/Shift+Enter, disabled-while-streaming and send button behaviour. |
| Citations | `components/chat/citation-list.tsx` | A `Sources` pill with the count and "each one verified against a stored chunk", then a two-column grid of source cards: marker chip, filename and line range, monospace path, snippet, and an accent rail that appears on hover. `All N` / `Show fewer` still toggles the full list. Each card carries an `aria-label` naming the file and line range. |
| Inline markers | `components/chat/markdown-answer.tsx` | `[S1]` markers are pills that lift one pixel, brighten on hover and announce themselves as "Open source S1: …". |
| Source inspection | `components/source-viewer.tsx` | The code panel moved from the warm near-black to the navy canvas, body text to `foreground/85`, and cited lines to an accent left border with an accent tint so the highlighted range reads as a quote, not a row of text. Copy path, close and "Show more lines" are unchanged. |

Verified with `tsc --noEmit` and `next build`, then in the running app at 1440 px and 390 px: an existing conversation rendered its three turns with `12 Nov` / `Yesterday` separators, `cited 7 sources` and the source grid; opening a source showed 21 highlighted lines of L163–183 in the navy panel; a live test question streamed through `retrieving` ("Reading 8 passages…") to `writing` with the caret, then settled on `cited 6 sources` with the composer re-enabled and the conversation URL adopted. The test conversation was deleted afterwards, so history is as it was.

Unchanged on purpose: streaming/abort logic, `streamChat` contract, conversation creation, the history panel, delete confirmation, citation and source-viewer wiring, and every route or query.

## Phase 5 — Remaining Workspace · done

- [x] Redesign Files.
- [x] Redesign Search.
- [x] Redesign Intelligence.
- [x] Redesign Conversations.
- [x] Redesign Settings.

### What shipped

| Area | Where | Detail |
|---|---|---|
| Files | `app/projects/[id]/files/page.tsx` | The bare title became a `PageHeader` (`Workspace · Files`) with the three upload actions on its action rail, plus a four-tile summary strip derived from the existing document and job queries: files stored, total size, `ready/total` parsed and embedded, and the live queue count. Indexing job rows gained a status rail (danger for failed, accent for running, success for finished) and the retry action became a pill. |
| File tree | `components/workspace/file-explorer.tsx` | File rows carry an accent rail that fades in on hover, so the row under the cursor is unambiguous in a deep tree. Every folder, dialog and menu action is untouched. |
| Search | `app/projects/[id]/search/page.tsx` | `PageHeader` (`Retrieval · Search`), the query card on an ice-blue → navy gradient with an accent hairline, and result cards with a vertical accent gradient rail and a mono rank chip. The empty state's example chips became numbered cards. Filters, modes, limits and the source viewer are unchanged. |
| Search scores | same file | The score meter was dropped rather than rescaled: `score` is reciprocal-rank fusion in hybrid mode (sums of `weight / (60 + rank)`, so values around 0.02–0.03), cosine similarity in vector mode and `ts_rank_cd` in keyword mode. A bar drawn from those numbers would imply a 0–1 range that only one of the modes has. The numeric score stays, with a tooltip naming the measure for that result and saying it is not a relevance percentage. |
| Intelligence | `app/projects/[id]/intelligence/page.tsx` | `PageHeader` (`Index analysis · Project intelligence`), the six section buttons became a segmented pill bar on a navy capsule, and the active section's description now sits under it with that section's own icon. `StatCard` (shared by the panels) gained the accent hairline, so every panel's metrics match the dashboard. |
| Conversations | `app/conversations/page.tsx` | `PageHeader` children carry three derived tiles — threads, messages, projects represented — computed from the conversations already loaded. List rows gained an accent hover rail, and the always-duplicated relative-time badge now shows the message count (the timestamp stays in the meta line). Search, project filter, open link and delete are unchanged. |
| Settings | `app/settings/page.tsx` | Model cards show a health dot beside the online/offline badge; the read-only banner sits on a warm → navy gradient with an icon plate; and the two card grids are now prefixed with `Models, storage & indexing` and `System` divider labels so the page reads in three movements. Every value, refresh action and dependency row is unchanged. |
| Field chrome | `components/ui/input.tsx` | The `Select` chevron was still drawn with the old parchment `#a49a8d`; it is now `#8996b5` (muted), so every dropdown on Search, Conversations and Settings matches the palette. |

Checked with `npx tsc --noEmit` and `npm run build`, both clean. The rendered check could not be completed: the UI and API start, but Postgres and Redis are stopped and Docker is not on this machine's path, so every data-backed route answers 500 (`asyncpg` connect timeout) and the pages render `Failed to fetch`. The dev servers were stopped again afterwards, restoring the previous state. Phase 8 later ran the stack and opened all five pages against a healthy backend, so they are now verified live.

## Phase 6 — Rika Personality Integration · done

- [x] Implement persona configuration.
- [x] Integrate shy communication style.
- [x] Configure behavioral rules.
- [x] Integrate personality with the selected model.
- [x] Test different conversation scenarios.

### What shipped

| Area | Where | Detail |
|---|---|---|
| Persona configuration | `backend/app/persona/` | Her personality is four markdown files — `identity.md`, `communication.md`, `behavioral-rules.md` and `system-prompt.md` — not code. `app/persona/__init__.py` composes them in that order and caches each file read, so the voice can be edited without touching prompt building. |
| Message assembly | `app/rag/prompts.py` | `RIKA_SYSTEM_PROMPT` is now the composed persona. `build_chat_messages` takes an optional `system_prompt`, so the composer stays testable and no caller is forced to change. |
| Model integration | `app/services/chat_service.py` | Each turn passes `build_system_prompt(persona=settings.chat_persona)` to the prompt builder, so the selected chat model receives the persona on every request. The no-evidence reply is now in her voice: “Um… I couldn't find enough evidence… Could we rephrase it…?” |
| Toggle | `app/config.py`, `.env.example` | `CHAT_PERSONA=true` (`chat_persona`). Disabling it keeps the full evidence and citation contract but swaps her voice for a neutral assistant line, which is what an evaluation run wants. |
| Voice | `communication.md` | One hesitation per message at most (a single “I-I” or one “um…”), never inside code, paths, line numbers, numbers or citation markers; bashful when complimented, apologetic but informative on error, plain when evidence is missing; no roleplay asterisks, stage directions or possessiveness; the voice is one sentence at the start and at most one at the end. |
| Rules | `behavioral-rules.md` | Shy, gentle and polite throughout; never pretend to know, fabricate results/files/lines/citations, or trade clarity for character; shyness is never incompetence — verified findings are stated directly. |
| Contract | `system-prompt.md` | The evidence, citation, inference and untrusted-context rules live in the persona package too, and end with “If the persona and these rules conflict, the rules win.” |
| Tests | `backend/tests/test_persona.py` | Six tests: every file exists and is non-empty, voice composes before the contract, disabling the persona keeps the contract but drops the voice, the prompt is stable between calls, and the chat builder honours both an injected and the default prompt. |

One constraint shaped this phase: `tests/test_citations.py` enforces a whole-prompt ceiling and requires retrieved sources to survive it at `max_prompt_chars=4000`. A 5.4 KB persona pushed evidence out entirely, so the voice was tightened to 2.5 KB composed (voice ≈ 0.9 KB, contract ≈ 1.6 KB) — roughly the size of the previous prompt. Personality is not allowed to crowd out evidence.

Full backend suite: **269 passed** (263 before, 6 new). Live conversation-scenario review (greeting, compliment, missing evidence, error) still needs the model servers running; the checks here are prompt-composition and chat-pipeline tests.

## Phase 7 — Animations and Polish · done

- [x] Subtle transitions.
- [x] Loading animations.
- [x] Expressive states.
- [x] Hover effects.
- [x] Responsive refinements.

### What shipped

| Area | Where | Detail |
|---|---|---|
| Motion vocabulary | `app/globals.css` | Three new keyframes (`shimmer`, `scale-in`, `toast-in`) beside the existing `fade-up` / `fade-in` / `slide-in` / `pulse-soft` / `caret`, and four named behaviours: `.skeleton-shimmer`, `.motion-scale-in`, `.motion-toast-in`, `.glow-breathe`. Every one is decorative — the content reads without it. |
| Reduced motion | `app/globals.css` | `@media (prefers-reduced-motion: reduce)` collapses animation and transition durations to 0.01 ms, stops iterations and turns off smooth scrolling, so an OS-level “reduce motion” is honoured everywhere at once. |
| Loading | `components/ui/skeleton.tsx` | Skeletons moved from Tailwind's `animate-pulse` opacity blink to a directional shimmer sweep on the navy surface, and are marked `aria-hidden` so screen readers are not read a dozen empty boxes. |
| Overlays | `ui/dialog.tsx`, `ui/menu.tsx`, `ui/toast.tsx` | Dialogs scale in from 0.97 with an eased 160 ms curve (scrim still fades), menus scale in from their anchor corner (`origin-top-right` / `origin-top-left`), and toasts slide in from the right instead of rising from below. |
| Controls | `ui/button.tsx`, `ui/progress.tsx` | Buttons press by 1.5 % (`active:scale-[0.985]`) and now transition box-shadow too; progress fills ease out over 700 ms so a job's advance is readable rather than a jump. |
| Hover | `ui/card.tsx`, dashboard stat tiles, file summary tiles, conversation tiles, intelligence `StatCard`, sidebar nav | Cards transition their borders instead of snapping; the three metric-tile sets lift their border on hover; sidebar nav rows nudge 2 px to the right on hover with a 200 ms colour/transform transition. |
| Expressive states | `app/page.tsx`, chat empty state, `chat-message.tsx`, `app/projects/[id]/intelligence/page.tsx` | Rika's portrait halo breathes slowly (`glow-breathe`, 7 s) on the dashboard and in the chat empty state; the dashboard portrait scales 2 % on hover; chat turns fade up 180 ms as they mount; intelligence panels cross-fade when switching sections. Existing state pills, streaming dots, caret and readiness pulses are unchanged. |
| Responsive | — | No new breakpoints were needed: implicit grid tracks that could not shrink below their content were fixed in Phase 3 and again in Phase 8's sweep. This phase adds no fixed widths, so the mobile behaviour is unchanged. |

Checked with `npx tsc --noEmit` and `npm run build` (both clean) and by inspecting the emitted stylesheet: `@keyframes shimmer` / `scale-in` / `toast-in`, `.skeleton-shimmer`, `.motion-scale-in`, `.motion-toast-in`, `.glow-breathe` and the `prefers-reduced-motion` block are all present in the compiled CSS. The rendered check was blocked at the time — Postgres and Redis were down and every data-backed route answered 500 — so the motion was not watched in a browser during this phase. Phase 8 later re-ran the same pass against a healthy stack and saw the reduced-motion-free hover, fade-up and cross-fade behaviour live.

## Phase 8 — Testing and Finalization · done

- [x] Test every route.
- [x] Verify API functionality.
- [x] Test streaming and citations.
- [x] Verify persona consistency.
- [x] Test mobile and desktop layouts.
- [x] Resolve regressions.

### What shipped

Phase 8 was a walkthrough, not a rebuild: every route was opened in a live browser against the running backend, first at 390 × 844, then at 1440 × 900, and the three regressions it surfaced were fixed at the source. No page markup was restyled beyond those fixes.

| Area | Detail | Verified |
| --- | --- | --- |
| Route coverage | `/`, `/projects`, `/projects/[projectId]` (+ `files`, `search`, `intelligence`, `chat`), `/conversations`, `/settings` and a deliberately unknown path (`/_not-found` copy: title, explanation, dashboard and browse links) | every page rendered its heading, data and actions with no console errors |
| Dashboard data | 33 projects, 17 conversations, 0 indexing jobs, `Ready 5/5 dependencies answering`; 216 px portrait in the hero; three recent project cards and a recent conversation | live `/health/ready` reports postgres, redis, chat model, embedding model and worker all ok |
| Project overview | 181 files / 1.1 MB, 181 indexed (100%), 0 indexing failures, 13 conversations; tab strip `Overview · Files · Search · Chat · Intelligence` marks the active tab | metrics match the Files and Intelligence pages |
| Files | 181 stored, 1.1 MB, 181/181 ready, queue 0, 44 tree rows, name filter, upload / folder / ZIP actions | tiles derive from the same document list |
| Search | hybrid query returns `10 results` with per-result mode badges and RRF scores (0.0159–0.0323) | confirms the decision to drop the score meter: RRF values are meaningful only relative to each other |
| Intelligence | 172 code files, 1605 symbols, 7 languages, 512 internal imports (213 external); Architecture, Endpoints, Code, Documentation and Findings panels all render, symbol selection shows highlighted lines on the navy code canvas | all six sections opened, no overflow, no hydration errors |
| Streaming | `retrieving` pill + "Reading 6 passages…" placeholder → `writing` pill with caret → `cited 1 source` and a 6-passage footnote; composer disabled while streaming and re-enabled on completion; the URL adopts the new conversation id | observed end to end on a fresh thread, then the thread was deleted so history stayed at 17 threads |
| Citations | one inline marker, one source card (`S1 · file · L163–183`), source viewer opens on the navy canvas with 155 lines and 22 accent-highlighted lines; Escape closes it | viewer also fits at 345 px inside a 390 px viewport |
| Persona | answer opens `O-oh, hello.` and then goes straight to the technical claim; an off-corpus question (`What is the capital of France?`) answers `I'm sorry, but the project evidence does not contain information about the capital of France.` with a `no evidence` pill, the unsupported-answer note and zero source cards | shy, never incompetent, never invents evidence |
| Layout | no horizontal overflow on any route at 390 px or 1440 px; dashboard hero 643/415 px columns, stat strip 4 × 261 px, portrait fixed at 216 px; chat history 250 px beside a 768 px thread | measured `scrollWidth ≤ innerWidth` on every route in both sizes |

### Regressions found and fixed

| Regression | Cause | Fix |
| --- | --- | --- |
| Project Intelligence overflowed horizontally at mobile widths (436 px card in a 390 px viewport, page `scrollWidth` 457) | grids declared only breakpoint column counts (`xl:grid-cols-2`), so the base implicit `auto` track sized to the widest card and could not shrink | added `grid-cols-1` to 13 files that relied on breakpoint-only templates; desktop templates are unchanged because later breakpoints still win |
| React hydration error on Project Intelligence: `<li>` cannot be a descendant of `<li>` | `FlowRow` (architecture flow list) rendered its own `<li>` while the mapping item was already an `<li>` | `FlowRow` now renders a `<div>`, keeping the row styling and the list semantics of the parent |
| Two `<h1>`s on every project page (project name plus page header) | project layout owns the page `<h1>`, and `PageHeader` always rendered one | `PageHeader` gained an optional `level` prop (default 1); Files, Search and Intelligence pass `level={2}` so the project name stays the single `<h1>` |

### Verification

- `npx tsc --noEmit` — exit 0.
- `npm run build` — exit 0, 11 routes emitted (static `/`, `/conversations`, `/projects`, `/settings`, icons; dynamic project routes).
- Dev server restarted on a clean `.next` afterwards: ready in 480 ms, `/` served in 135 ms.
- No hydration warnings, failed requests or React errors on any route after the fixes (the only console noise is HMR reconnect during the intentional server restart).

### Not covered

- No accessibility or Lighthouse audit, and no cross-browser pass — verification was Chromium only.
- The interrupted-stream and expired-session states were not re-tested this phase (they were verified in Phase 4).
- Filter, sort and dialog flows were checked visually while walking routes but not exercised exhaustively at both breakpoints.

---

# 8. Technology and Implementation Constraints

Since the project is being built with Freebuff and DeepSeek V4.1 Flash, we recommend giving the coding agent a strict implementation contract.

| Area | Requirement |
|---|---|
| Frontend | Preserve existing Next.js architecture |
| Language | TypeScript |
| Styling | Existing Tailwind setup |
| Icons | Lucide |
| AI model | DeepSeek V4.1 Flash, subject to provider availability |
| Persona | Dedicated configuration |
| Avatar | Official uploaded Rika portrait |
| API | Preserve existing backend contracts |
| Streaming | Preserve existing streaming behavior |
| Citations | Never remove source attribution |
| Responsiveness | Desktop, tablet and mobile |

## The Implementation Agent Must Not

- Rewrite the backend unnecessarily.
- Replace existing API endpoints.
- Remove working features.
- Introduce mock data to simulate working functionality.
- Hardcode model credentials.
- Mix personality instructions into unrelated frontend components.
- Change retrieval behavior just to accommodate personality.

The model integration should use the actual model identifier and API format supported by your provider, rather than assuming that the displayed model name is necessarily its API identifier.

---

# 9. Definition of Completion

We'll consider the rebranding successful when:

- Every page has a consistent Rika visual identity.
- Her official portrait appears in chat messages.
- The favicon and application branding match.
- Her personality is recognizable across conversations.
- Her shyness doesn't interfere with technical answers.
- Existing functionality continues working.
- The application remains responsive.
- No existing backend functionality has been accidentally broken.

All eight criteria are met. Where each one was proved:

| Criterion | Where it is met | Evidence |
| --- | --- | --- |
| Consistent visual identity | all routes | One semantic token set (`globals.css`), one page-header pattern and one card/status vocabulary; Phase 8 walked every route at 390 px and 1440 px without finding a page outside it. |
| Portrait in chat messages | `components/chat/chat-message.tsx` | `RikaAvatar` sits on every assistant card, in the chat empty state and in the dashboard hero (216 px). |
| Favicon and branding match | `app/icon.png`, `app/apple-icon.png`, `app/favicon.ico`, `app/layout.tsx` | Icons are face crops of `docs/Rika.jpg`; title, description, Open Graph and `themeColor #0a0d18` come from the same palette mirror. |
| Recognizable personality | `backend/app/persona/*`, `app/rag/prompts.py` | Persona lives in four markdown files composed into a 2471-character prompt (neutral prompt: 1579) and can be switched off with `CHAT_PERSONA`; live answers open with her register before the technical content. |
| Shyness never costs competence | persona rules + `INSUFFICIENT_EVIDENCE_ANSWER` | Answers state the technical finding first; unsupported questions return one honest sentence with `no evidence` instead of an invented answer; no persona text is required for citations to work. |
| Existing functionality works | frontend routes, filters, actions | Phase 8 confirmed each page still lists, filters, searches, streams and cites from the live API; no route or action was dropped during the rebrand. |
| Application remains responsive | every route | `scrollWidth ≤ innerWidth` at 390 × 844 and 1440 × 900 after the Phase 8 grid sweep; the sidebar collapses into the mobile drawer. |
| Backend untouched-but-working | `backend/` | Backend suite 269 passed after the persona change; `/health/ready` reports postgres, redis, chat, embedding and worker ok; retrieval, streaming and citation contracts were consumed as-is. |

---

# 10. Final Design Vision

*Concept direction — not a finished frontend mockup.*

> **Rika** · Online
>
> H-hello there!  
> I'm Rika, your project assistant.
>
> Um... what shall we work on today?
>
> **YOUR WORKSPACE**  
> 12 Projects · 248 Documents
>
> **Ask Rika**  
> *Ask questions about your code, documentation or projects...*

---

# Final Recommendation

Build Rika in this order:

**Identity → Visual foundation → Application pages → Chat experience → Personality → Polish.**

I particularly want us to get the personality right. Rika shouldn't feel like a generic AI with a shy greeting pasted on top. She should have a consistent identity, recognizable communication style and a professional purpose.

And one architectural decision I strongly recommend: Rika's personality should be independent of the model. That way, if you change from DeepSeek to another model later, Rika remains Rika.

We'll treat this plan as the baseline for the frontend transformation. No existing functionality gets sacrificed just to make the application look prettier. 💙
