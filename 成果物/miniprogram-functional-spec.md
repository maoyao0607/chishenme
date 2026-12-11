# Family Meal Ordering Mini Program — Functional Design Specification

> **Scope:** This document describes **functionality only** — features, roles, business rules, data constraints, states, and behaviors. It intentionally contains **no visual design, styling, color, typography, spacing, or layout specification**. For visual/interaction design see [the UI/UX redesign document](miniprogram-ui-ux-redesign.md).
>
> **Basis:** Existing behavior is taken from the implemented pages under `code/miniprogram/src/pages/**` and confirmed rules in [the product design](miniprogram-menu-design.md). Where the implementation is more specific than the earlier design, the implementation is authoritative.

---

## 0. Document Information

| Item | Value |
| --- | --- |
| Version | 1.0 (functional specification) |
| Platform | WeChat Mini Program (native, TypeScript client) + Python/FastAPI backend + MySQL 8 |
| Document type | Functional specification (behavior only, no UI styling) |
| Audience | Frontend/backend engineers, product, QA, acceptance reviewers |
| Related docs | [Product design](miniprogram-menu-design.md), [Implementation plan](miniprogram-implementation-plan.md), [UI/UX redesign](miniprogram-ui-ux-redesign.md) |

---

## 1. Overview

A WeChat mini program where members of a household ("family") share a recipe book and place meal orders to each other.

- A member selects published dishes from the family recipe book, sets quantities and per-dish notes, picks **one** recipient member, and sends an order.
- The recipient is notified (WeChat subscription message, with an in-app inbox as the reliable fallback) and can **accept** or **reject** the order with an optional note.
- Multiple independent families can exist; all data is isolated per family.
- There is **no administrator role**. Families are formed through invitations. Members can only leave themselves; the last member to leave dissolves the family.

---

## 2. Glossary

| Term | Meaning |
| --- | --- |
| User | A WeChat user, identified by `openid` (unique per mini program); `unionid` used across apps. |
| Family | The tenant / data-isolation unit. |
| Member | The relationship between a user and a family. In MVP a user belongs to at most one family. |
| Invite | A credential to join a family: share card, mini-program code, or 6-digit code. |
| Dish (Recipe) | A shared dish entry within a family (name, media, category, description, tags, Douyin link). |
| Order | One meal-order request created by a sender, containing several dish items, targeting one recipient. |
| Recipient | The single family member an order is sent to. |
| Inbox | In-app notification center; the reliable delivery fallback for subscription messages. |

---

## 3. Roles and Permissions (no-admin model)

There is exactly **one role**: family member. All members are equal; the creator has **no special privileges**.

| Operation | Who can do it | Notes |
| --- | --- | --- |
| Create a family | A user with no family | Creator becomes the first member automatically. |
| Invite a new member | Any member | Subject to the 5-member cap. |
| Browse family recipes | All members of that family | Strictly isolated by `family_id`. |
| Add a dish | Any member of that family | |
| Edit / delete a dish | Only the dish's current creator who is still in the family | Other members are read-only. |
| Create and send an order | Any member | May target any **other** current member of the same family. |
| Respond to an order (accept/reject) | The designated recipient | |
| Cancel an order | The sender | Only while the order is pending. |
| Leave a family | The member themself | |
| Dissolve / clean up a family | No human action; **auto-dissolved when the last member leaves** | |

**No-admin consequences:** No one can remove another member; a member can only leave. When the last member leaves, the family is dissolved and member-side access is closed.

---

## 4. Data Isolation and Membership Lifecycle

- The server resolves the acting user's membership and family from the **login session**. The client must never pass `family_id` as a permission basis.
- All family data is authorized against the current membership, except the invite-preview entry point.
- A user has **at most one active membership record**. Leaving writes a `left_at` timestamp and keeps history; rejoining (including rejoining the same family) creates a new membership.
- An order binds the membership relations of sender and recipient **at send time**. Only a party whose current membership matches may view the list, detail, and related messages. After one party leaves, the other current participant can still view it; a rejoined member does **not** regain access to old orders.
- Dishes left by a departed member remain visible and orderable in the family. While the author is away, no one can edit/delete their dishes; if the author rejoins the original family, editing rights over their own dishes are restored.
- Leaving invalidates invites the leaver created, cancels pending orders involving the leaver, and notifies the other party still in the family. The last member leaving dissolves the family.
- Private images are served via short-lived URLs issued only to parties with read permission on the dish/order; after leaving, no new URLs are issued and issued URLs expire.

---

## 5. Invitations and Joining

### 5.1 Invite forms (may coexist)
1. **WeChat share card** — `onShareAppMessage`, path `pages/index/index?invite=<token>`.
2. **Mini-program code** — `wxacode.getUnlimited`, `scene=invite_<token>` (for scanning / posters).
3. **6-digit invite code** — manually entered, for verbal sharing.

### 5.2 Invite rules
- Invite fields: `token` (random, unguessable), `family_id`, `created_by`, `expires_at`, `max_uses`, `used_count`, `status`.
- Default validity **7 days** (configurable).
- **Family capacity = 5 members including the creator.** When full, joining is paused; still-valid invites can be used again once a slot frees up.
- `max_uses` defaults to the family's remaining slots to prevent over-issue.
- An invite is invalidated when its inviter leaves or the family is dissolved.
- The server re-validates, in the same join transaction: credential, family capacity, invite usage count, inviter's active membership, and applicant's membership. Usage count is decremented/incremented only after a successful join.

### 5.3 Idempotency and anti-abuse
- Repeated clicks on the same invite by the same user: if already in a family → prompt; if already in this family → enter the family.
- Share/scan use random tokens; the 6-digit code maps independently to the same invite. Mini-program code parameters are verified against the publishing account.
- Invite preview and join endpoints are rate-limited; per-`openid` join to the same family is idempotent.

### 5.4 Join validation outcomes
- If the invite exists, is unexpired, under its usage limit, the family is not full, and the inviter is still a member → join succeeds and the user lands in the recipe home.
- Otherwise a specific failure reason is shown (see §11).
- After a successful join, the user is offered an opt-in "subscribe to next order notice" action (requires explicit user tap).

---

## 6. Dish (Recipe) Management

- Family-scoped; readable by all members.
- **Add:** any member. **Edit/delete:** only the creator. Delete is a **soft delete** (`deleted_at`); existing orders are unaffected because they rely on snapshots.
- **Fields:** name, cover / multiple images, category (meat / vegetable / soup / staple / other), ingredients or description, tags, Douyin link, creator, timestamps.
- **Duplicates:** a same-name warning is shown but not enforced.

### 6.1 Image upload and content safety
- Upload via `wx.chooseMedia` → `wx.uploadFile` → backend stores to object storage → returns an asset id. Client compresses before upload.
- Limits: single image ≤5 MB; formats jpg/png/webp; **up to 9 images per dish**.
- Every dish version is subject to content review, then published. A new dish pending review is visible **only to its creator** and cannot be ordered yet. Editing while pending/rejected keeps the previously published version; review callbacks match by version. A pending version that times out or is interrupted becomes invalid and can be resubmitted; the creator sees the rejection reason. Failed uploads/writes are cleaned up to avoid orphan files.

### 6.2 Douyin link
- Provides "copy Douyin link", telling the user to view it in Douyin.
- Only HTTPS with an explicit host allowlist is accepted (e.g. `douyin.com`, `www.douyin.com`, `v.douyin.com`). The backend validates the resolved hostname.

---

## 7. Orders

### 7.1 State machine

| Current state | Action | Result |
| --- | --- | --- |
| Local draft | Sender submits | New **sent** (pending) |
| sent | Recipient first views | Records `viewed_at`; remains pending |
| sent | Recipient accepts or rejects | **accepted** or **rejected**, with optional note |
| sent | Sender cancels, or either party leaves | **cancelled**, with reason recorded |
| accepted / rejected / cancelled | View | Terminal; to re-order, create a new order |

### 7.2 Creation rules
- Must select at least one **published, non-deleted** dish; quantity is a positive integer (**1–99**).
- Exactly **one recipient**, who must be an active member of the same family **other than the sender**. If the sender is the only member, the send area guides them to invite others.
- At send time, capture a **snapshot** of each dish: name, category, image asset, quantity, note. After the dish is edited/deleted, orders keep showing the original snapshot; images still referenced by historical orders are retained.
- Title defaults to "今晚吃什么" (editable, ≤40 chars). Optional order note (≤500 chars). Optional per-dish note (≤200 chars each).

### 7.3 Response rules
- Cancel, accept, and reject all require the order to still be **pending**.
- On concurrency, the first committed operation wins; the other party sees the refreshed state on reload.
- Viewing and WeChat-send are recorded separately.

### 7.4 Idempotency
- Retrying the same send intent reuses the **idempotency key**. Same key + same content returns the original order; same key + different content returns a conflict. If a dish or recipient becomes invalid, the draft is preserved and the user is prompted to adjust.

---

## 8. Notifications

1. The order, items, events, the recipient's inbox message, and the WeChat send job are committed **in one transaction**. After success the sender sees "sent; the other party can view it in the mini program." Response results and the sender's inbox message are committed together; when the sender cancels, a message is written to the recipient's inbox.
2. The background worker attempts a WeChat subscription send **only for new orders**, re-verifying the order is pending and both parties are active first. A successful WeChat API return is recorded as "accepted by WeChat"; the actual call determines the result.
3. Clear failures (unauthorized, template unavailable) end the job; clearly retryable failures are retried a limited number of times; unknown results are not auto-resent. Opening a notice re-validates membership.
4. The **Order tab indicator** is driven by the recipient's pending orders; the **Inbox unread indicator** is driven by unread messages. The subscription prompt is only invoked on an explicit user tap.

---

## 9. Screen-by-Screen Functional Specification

> Screens are described functionally (purpose, fields, actions, validation, states, errors, permissions). Visual specifics are out of scope.

### 9.1 App Entry — Account & Family Hub (`pages/index`)

**Purpose:** Authenticate, then route the user by family membership; host onboarding (create/join) and family management when applicable.

**Entry points:** app launch; share card; mini-program code (`scene=invite_...`); WeChat notice deep-link (order id).

**Functional states:**
- **Not logged in:** shows a login action. Login uses `wx.login` → backend `code2Session` → `openid`/`session_key`/`unionid`. Local/dev also supports test accounts (mock members).
- **Logged in, no family (onboarding):**
  - *Create family:* name field (required, ≤60 chars, duplicates allowed); on submit creates the family and makes the user the first member, then goes to recipe home.
  - *Join family:* enter a 6-digit invite code (or arrive via invite link/scan); calls invite preview then join; shows preview info (family name, inviter, "n/5 members"); on success goes to recipe home.
  - Displays "a person can belong to only one family".
- **Logged in, has family (management):**
  - Shows family name, member count (n/5), member list.
  - Create invitation when n < 5; copy invite code; share card; generate/save mini-program code.
  - Subscribe-to-next-order-notice action (opt-in).
  - Legal links (terms, privacy).
  - Leave family (confirm; warns data stays in the family, access is lost, own pending orders are cancelled; last member is warned the family will dissolve) → returns to onboarding.
  - Switch test account (dev only).

**Deep-link handling:** a validated invite or order entry is restored after login; an invalid order entry shows "this order can no longer be viewed".

**Errors:** authorization refused / network failure → retry prompt; invite invalid/expired/full → specific reason.

### 9.2 Recipe Home (`pages/home`)

**Purpose:** Browse the family's shared recipes and start ordering.

**Data/controls:** family context (name, member count n/5, tap → members); search box (by dish name); category filter (all / meat / vegetable / soup / staple / other); recipe list (image, name, category, creator); add-dish action; "go to order" action.

**Behavior:** open a card → dish detail; creator sees edit/delete actions; pull-to-refresh; infinite scroll pagination (page increments while `dishes.length < total`).

**Permissions:** non-creators get no edit entry.

**States/errors:** empty → "还没有菜谱，先加一道"; search empty → "没找到相关菜谱"; skeleton/loading.

### 9.3 Dish Detail (`pages/dish/detail`)

**Purpose:** View a dish and add it to an order.

**Data:** cover image / multiple images; name, category, status; review reason (creator, when rejected); tags; description; creator and time; Douyin link row with "copy link".

**Behavior:** copy Douyin link (`wx.setClipboardData`, prompt to view in Douyin); add to order (carries the dish into the order cart); creator sees edit.

**Permissions/states:** other members see the published version; the creator additionally sees pending status and rejection reason. A pending-only dish is not orderable by others.

### 9.4 Dish Create/Edit (`pages/dish/edit`)

**Purpose:** Create or edit a dish and submit for review.

**Fields & limits:**
- Images: up to **9**; compressed on upload; submitted per version for review.
- Name: required, **≤64** chars.
- Category: picker (meat / vegetable / soup / staple / other).
- Description: multi-line, optional, **≤1000** chars.
- Tags: optional, comma-separated; **≤10 tags, each ≤16 chars** (duplicates removed).
- Douyin URL: optional, **≤1024** chars, HTTPS + host allowlist.
- Douyin title: optional.

**Behavior:** save → submit → (images reviewed asynchronously) → back to list/detail; failures prompt. Loading/idempotent submit to prevent duplicates.

**Validation:** name required; link format; image count/size; tag count/length.

### 9.5 Order Create (`pages/order/create`)

**Purpose:** Select dishes → choose one recipient → send.

**Sections/controls:**
1. Selected dish list: dish image, name, quantity stepper (**1–99**), per-dish note (**≤200**), remove.
2. "Add from recipes": opens a dish picker with search + pagination.
3. Recipient: **single select** among family members (excluding self).
4. Title: optional, default "今晚吃什么", **≤40**.
5. Note: optional, **≤500**.
6. Send action.

**Behavior:** adjust quantity; switch recipient; on success navigate to order detail with "sent; the other party can view it in the mini program".

**States/errors:** empty cart disables send; loading + idempotency key prevents duplicates; missing recipient prompts; if the sender is the only member, guide to invite; on timeout preserve draft and idempotency key; if the recipient leaves, prompt to reselect.

### 9.6 Order List (`pages/order/list`)

**Purpose:** View orders as sender or recipient.

**Controls:** role switch **initiated / received** (indicator = pending); status filter **all / pending / accepted / rejected / cancelled**; order rows (title, counterpart name, item count, status label, time).

**Behavior:** open row → order detail; pull-to-refresh; pagination; "received" surfaces pending first.

**States:** empty → "暂无点单".

### 9.7 Order Detail (`pages/order/detail`)

**Purpose:** View full order and respond.

**Data:** status timeline (`order_events`); title / sender / recipient / time; dish item list as **snapshot** (image / name / quantity / note); order note; status-dependent action area.

**Actions by perspective/status:**

| Perspective | Order status | Available actions |
| --- | --- | --- |
| Recipient | pending | Accept or reject, with optional note |
| Sender | pending | Cancel; see whether the other party has viewed |
| Any authorized participant | accepted / rejected / cancelled | View history |

**Behavior:** first open records `viewed_at`; opening from the inbox marks the corresponding message read; a response writes an inbox message to the sender; on concurrency conflict show the latest state.

**Errors:** deleted dish → use snapshot; departed participant → show historical identity and applicable cancel reason; old notices open under current membership permissions.

### 9.8 Inbox (`pages/inbox`) — `pages/inbox`

**Purpose:** In-app notification center (reliable fallback to subscription messages).

**Data:** notification rows (order notices / system) with title, summary, time, unread indicator; "subscribe to next order notice" action; "mark all read".

**Behavior:** open a row → corresponding order detail and mark read; mark-all-read; pagination; empty → "暂无通知".

### 9.9 Legal (`pages/legal/privacy`, `pages/legal/terms`)

**Purpose:** Display the privacy policy and user terms. Static content; reachable from the account hub.

---

## 10. Field Constraints and Validation

| Field | Constraint |
| --- | --- |
| Family name | Required; ≤60 chars; duplicates allowed |
| Invite code | 6-digit code (input box allows up to 24 chars); server validates existence/expiry/uses/capacity |
| Dish name | Required; ≤64 chars |
| Dish description | Optional; ≤1000 chars |
| Dish tags | Optional; ≤10 tags, each ≤16 chars; comma / 、separated; de-duplicated |
| Dish images | ≤9 per dish; single image ≤5 MB; jpg/png/webp |
| Douyin URL | Optional; ≤1024 chars; HTTPS + host allowlist |
| Order title | Optional; default "今晚吃什么"; ≤40 chars |
| Order item quantity | Integer 1–99 |
| Per-dish note | Optional; ≤200 chars |
| Order note | Optional; ≤500 chars |
| Response note | Optional; ≤500 chars |
| Recipient | Exactly one; active same-family member other than self |
| Dish selection | ≥1 published, non-deleted dish |

---

## 11. Empty, Error, and Edge States

| Scenario | Expected behavior |
| --- | --- |
| No family | "还没有家庭，创建或加入一个" |
| No recipes | "还没有菜谱，先加一道" |
| No orders | "暂无点单" |
| No notifications | "暂无通知" |
| Search returns nothing | "没找到相关菜谱" |
| Invite invalid / over usage limit | Ask the family to re-send an invite |
| Family full | Retry a still-valid invite after a slot frees up |
| Image under review / rejected | "审核中" placeholder / retry-upload entry; not publicly visible |
| Douyin link | "复制链接后在抖音中查看" |
| Two users contend for the last slot / one user applies to two families | Family capped at 5; one active membership per user; failure does not consume invite usage |
| Family goes from full back to a free slot | Still-valid, under-limit invites can be used |
| Login expires during invite entry | Restore the invite after login; re-validate on confirm |
| Send times out then retried | Same key + content produces exactly one order and one inbox message |
| Recipient viewed, sender cancels vs recipient responds concurrently | First commit wins; other party sees latest state |
| Unrelated family member / other family opens an order link | No access to order, messages, or associated images |
| WeChat authorization insufficient / send fails | Recipient can still see the pending order in the inbox |
| A party leaves; last member leaves | Pending orders cancelled; leaver loses access to old data; family dissolved closes member access |
| Dish renamed/re-imaged, rejected, or deleted | Old orders show historical snapshot; rejection keeps the published version |

---

## 12. Non-Functional (Behavioral) Requirements

- **Authorization:** every request resolves user and family from the session; never trust a client-supplied `family_id`. Message landing pages and image access enforce membership.
- **Consistency:** family creation and joining share the single-active-membership unique constraint; joining guards capacity and invite usage in one transaction. Leave, send, respond, and cancel validate membership and order state at commit time.
- **Idempotency:** order creation and dish creation accept idempotency keys; duplicate submissions collapse to one record.
- **Pagination:** members, recipes, orders, and notifications are paginated with indexes per family and common filters.
- **Caching/drafts:** on leaving, the client clears the family's local drafts and cache. Order drafts and idempotency keys survive transient timeouts.
- **Observability (behavioral):** order submission, inbox writes, and WeChat job results are logged separately for failure diagnosis.
- **Data retention (proposed default):** family history kept 30 days after dissolution; unreferenced images kept 7 days from entering recycle-candidate state; images still referenced by a valid dish version or a retained order are kept.

---

## 13. Out of Scope / Future

- **Core (current):** family create/invite/join/leave; shared recipes with creator-only edit/delete; images and Douyin links; single-recipient ordering, respond, cancel; in-app inbox and subscription notices.
- **Experience iterations:** richer search/category, favorites/frequently-ordered, "recently ordered" sorting.
- **Later evaluation:** "completed" marking, scheduled reminders, history statistics. Changes to family ownership and member permissions require re-confirming requirements.

---

## 14. Acceptance Scenarios

1. A user with no family creates a family (name ≤60) and becomes the first member; a second user joins via 6-digit code and sees the shared recipe book.
2. A family at 5 members rejects a further join without consuming invite usage; after one member leaves, a still-valid invite can be used again.
3. Only a dish's creator can edit/delete it; a non-creator sees read-only detail; deleting a dish does not change existing orders (snapshots preserved).
4. Sending an order requires ≥1 published dish and exactly one other member as recipient; quantity is constrained to 1–99; retrying the same send produces one order and one inbox message.
5. The recipient can accept or reject a pending order with an optional note; the sender sees the updated status and an inbox message; the sender can cancel only while pending.
6. Concurrent accept/cancel resolves first-commit-wins with the loser seeing the refreshed state.
7. An unrelated family member or a member of another family cannot view an order, its messages, or its images.
8. When WeChat subscription delivery fails or is unauthorized, the recipient still sees the pending order in the in-app inbox.
9. When the last member leaves, the family dissolves and member-side access closes; pending orders are cancelled.
10. A dish pending review is visible/orderable only after publication; editing a published dish while a new version is pending keeps the old published version visible.
